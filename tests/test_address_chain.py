import json
import importlib.util
import hashlib
import struct
import sys
import tempfile
import unittest
from functools import lru_cache
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
import AddressChain as A
import QueryTrace as Q

spec = importlib.util.spec_from_file_location('audit_chain',Path(__file__).resolve().parents[1]/'tools/audit-address-chain.py')
audit_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit_module)


@lru_cache(maxsize=1)
def pinned_dll():
    """Historical byte checks need the exact build, never today's system DLL."""
    candidates = [Q.DLL, *sorted((Q.DLL.parents[1]/'WinSxS').glob(
        'amd64_microsoft-windows-advancedtaskmanager_*/TaskManagerDataLayer.dll'))]
    for path in candidates:
        if path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest()==Q.DLL_SHA256:
            return path
    raise unittest.SkipTest('historical DLL fixture unavailable: '+Q.DLL_SHA256)


def pinned_session(*args,**kwargs):
    # Test-only input substitution. Production hash and byte guards stay intact.
    with patch.object(Q,'DLL',pinned_dll()):
        return A.Session(*args,**kwargs)


class Memory:
    created = 12345
    def __init__(self):
        self.blocks = {}
    def debugger(self):
        return False
    def read(self,address,size):
        for start,data in self.blocks.items():
            if start <= address and address+size <= start+len(data):
                return data[address-start:address-start+size]
        raise ValueError(f'unmapped {address:x}')
    def u64(self,address):
        return int.from_bytes(self.read(address,8),'little')


class AddressChainTests(unittest.TestCase):
    def test_walk_rejects_truncated_headers_and_bad_offsets(self):
        for data in (bytes(255),struct.pack('<I',8)+bytes(508),struct.pack('<I',512)+bytes(508)):
            with self.assertRaises(ValueError):
                A.walk_records(data)
        data = bytearray(512)
        struct.pack_into('<I',data,0,256)
        struct.pack_into('<Q',data,0x20,123)
        self.assertEqual(A.walk_records(data)[-1]['offset'],256)

    def test_retired_address_is_not_reused_as_provenance(self):
        p = A.Provenance()
        old = p.create(0x100,'Q1',1)
        self.assertEqual(p.retire(0x100),old)
        self.assertNotIn(0x100,p.live)
        new = p.create(0x100,'Q2',8)
        self.assertNotEqual(old['generation'],new['generation'])
        self.assertEqual(new['query'],'Q2')

    def test_actual_address_copy_completion_and_destructor(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            mem = Memory()
            session = pinned_session('unused',4321,folder,lambda *a:None,lambda s:None,memory=mem)
            session.base = 0x10000000
            session.send = Mock(return_value=True)
            session.refresh = Mock(return_value='')
            data = bytearray(512)
            struct.pack_into('<I',data,0,256)
            struct.pack_into('<Q',data,0x20,123)
            mem.blocks[0x1000] = data
            mem.blocks[0x2000] = bytes(0x220)
            mem.blocks[0x3000] = bytes(0x220)
            mem.blocks[0x9000] = struct.pack('<QQQ',0x1000,0x1200,0x1200)
            ret = session.base+0x45678
            mem.blocks[ret] = A.pe_bytes(session.image,0x45678,1)
            session.query_event('E',[1])
            for i in range(3):
                session.query_event('N',[1,0xc0000004,i*256,(i+1)*256])
            session.query_event('X',[1,4,0x1000,0x1200])
            session.dispatch('SEED',[1,0x1000,0x1200,0x1200,0x9000])
            session.query_event('R',[1,0])
            session.dispatch('CONVERT',[1,0x1100,0x2000,0x8000,ret])
            self.assertNotIn(0x2000,session.provenance.live)  # entry alone proves no completed write
            session.dispatch('DONE',[1,0x8008,0,40])
            first = session.provenance.live[0x2000]
            session.dispatch('COPY',[1,0x2000,0x3000,0x8000,ret])
            session.dispatch('DONE',[1,0x8008,0x3000,40])
            self.assertEqual(session.provenance.live[0x3000]['query'],first['query'])
            session.dispatch('DESTROY',[1,0x2000,ret])
            session.dispatch('ASSIGN',[1,0x2000,0x3000,0x8000,ret])
            self.assertFalse(session.provenance.live)  # same zero fields cannot revive destroyed source
            events = [json.loads(x) for x in (folder/'address-events.jsonl').read_text().splitlines()]
            copies = [x for x in events if x['kind']=='operation_end']
            self.assertEqual(len(copies),2)
            self.assertEqual(copies[1]['parent'],copies[0]['event'])

    def test_incomplete_queries_cannot_seed_provenance(self):
        with tempfile.TemporaryDirectory() as directory:
            s = pinned_session('unused',1,Path(directory),lambda *a:None,lambda s:None,memory=Memory())
            s.query_event('E',[1])
            s.query_event('N',[1,0xc0000004,0,256])
            with self.assertRaises(ValueError):
                s.dispatch('SEED',[1,0x1000,0x1200,0x1200,0x9000])
            self.assertFalse(s.raw)

    def test_all_pinned_instruction_bytes_match_allowed_dll(self):
        image = pinned_dll().read_bytes()
        for rva,expected in A.SITES.items():
            self.assertEqual(A.pe_bytes(image,rva,len(bytes.fromhex(expected))).hex(),expected,hex(rva))

    def test_every_pinned_build_names_only_verified_sites(self):
        roles = ('enter','ntqsi','exit','return','convert','copy','move','assign','destroy',
                 'default','free_buffer','swap','vector','aggregate','conflict')
        for sha, build in A.BUILDS.items():
            with self.subTest(sha=sha[:8]):
                self.assertEqual(sorted(build[r] for r in roles), sorted(build['sites']))
                self.assertIn(build['stride'], (0x220, 0x240))

    def test_installed_dll_matches_a_pinned_build(self):
        image = Q.DLL.read_bytes()
        sha = hashlib.sha256(image).hexdigest()
        self.assertIn(sha, A.BUILDS, sha)
        for rva, expected in A.BUILDS[sha]['sites'].items():
            self.assertEqual(A.pe_bytes(image, rva, len(bytes.fromhex(expected))).hex(), expected, hex(rva))

    def test_nonghost_exhaust_is_saved_without_provenance(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            mem = Memory()
            data = bytearray(512)
            struct.pack_into('<Q', data, 0x20, 99)
            struct.pack_into('<Q', data, 0x50, 42)
            mem.blocks[0x1000] = bytes(data)
            session = pinned_session('unused', 1, folder, lambda *a: None, lambda s: None, memory=mem)
            session.send = Mock(return_value=True)
            session.query_event('E', [1])
            for i in range(3):
                session.query_event('N', [1, 0xc0000004, i*256, (i+1)*256])
            session.query_event('X', [1, 4, 0x1000, 0x1200])
            session.dispatch('SEED', [1, 0x1000, 0x1200, 0x1200, 0x9000])
            self.assertEqual(session.record['dll_sha256'], hashlib.sha256(session.image).hexdigest())
            self.assertTrue((folder/'query-1-buffer.bin').is_file())
            self.assertFalse(session.raw)
            self.assertIsNone(session.active_since)
            session.send.assert_called_with('g\n')

    def test_induce_grows_only_selected_mismatches_then_resumes(self):
        with tempfile.TemporaryDirectory() as directory:
            session = pinned_session('unused', 1, Path(directory), lambda *a: None, lambda s: None,
                                     memory=Memory(), induce_queries=1, growth_threads=2, warmup_queries=1)
            session.send = Mock(return_value=True)
            plain = pinned_session('unused', 1, Path(directory), lambda *a: None, lambda s: None, memory=Memory())
            try:
                self.assertNotIn('gc', A.NTQSI_HOLD)
                self.assertIn('gc', plain.ntqsi_text())
                self.assertEqual(session.ntqsi_text(), A.NTQSI_HOLD)
                session.query_event('E', [3])
                session.query_event('N', [3, 0xc0000004, 0, 10])
                self.assertEqual(session.held, [])
                session.query_event('R', [3, 0])
                self.assertFalse(session.induce_finished.is_set())
                session.query_event('E', [3])
                session.query_event('N', [3, 0xc0000004, 0, 10])
                session.query_event('N', [3, 0xc0000004, 10, 20])
                session.query_event('N', [3, 0, 20, 20])
                self.assertEqual(len(session.held), 2)
                session.query_event('X', [3, 4, 0, 0])
                session.query_event('R', [3, 0])
                self.assertTrue(session.induce_finished.is_set())
                session.send.assert_called_with('g\n')
            finally:
                session.release_growth()

    def test_printf_newline_is_kept_out_of_nested_breakpoint_quotes(self):
        with tempfile.TemporaryDirectory() as directory:
            s = pinned_session('unused',1,Path(directory),lambda *a:None,lambda s:None,memory=Memory())
            s.base=0x10000000
            command=s.bp(10,0xb4a0,'CONVERT',['@rcx'])
            self.assertIn('$$><',command)
            self.assertNotIn('.printf',command)
            self.assertIn('\\n', (Path(directory)/'cdb/event-10.cdb').read_text())

    def test_return_read_error_detaches_without_losing_stdout_reader(self):
        with tempfile.TemporaryDirectory() as directory:
            s = pinned_session('unused',1,Path(directory),lambda *a:None,lambda s:None,memory=Memory())
            s.open[1]={'started':'test','tid':1,'calls':[],'r14':4,'output_vector':0x9000}
            with patch.object(A.threading,'Thread') as thread:
                s.handle_line('QT R 1 0')
                self.assertIn('unmapped',s.record['chain_error'])
                self.assertEqual(thread.call_args.kwargs['target'],s.detach)
            s.handle_line('QT G')
            self.assertTrue(s.markers['G'].is_set())

    def test_independent_audit_rejects_field_match_without_source_address(self):
        with tempfile.TemporaryDirectory() as directory:
            folder=Path(directory)
            data=bytearray(512)
            struct.pack_into('<I',data,0,256)
            struct.pack_into('<Q',data,0x20,123)
            (folder/'raw.bin').write_bytes(data)
            events=[
                {'kind':'raw_record','begin':0x1000,'end':0x1200,'capacity':0x1200,'address':0x1100,'query':'Q',
                 'buffer_file':'raw.bin','sha256':hashlib.sha256(data).hexdigest()},
                {'kind':'query_return','query':'Q','hr':0,'r14':4,'calls':[{'status':0xc0000004}]*3,
                 'published_buffer':[0x1000,0x1200,0x1200]},
                {'kind':'operation_begin','source':0x1100,'destination':0x2000,'operation':'CONVERT','tid':1},
                {'kind':'operation_end','operation_event':3,'source':0x1100,'destination':0x2000,
                 'operation':'CONVERT','tid':1,'query':'Q','parent':1,'result':0},
                {'kind':'conflict','current':0x2000,'existing':0x3000,'vector_end':0x2220,
                 'vector':{'address':'0x5000','begin':'0x2000','end':'0x2220','capacity':'0x2220'},
                 'current_identity':{'pid':0,'create_time':0},'existing_identity':{'pid':0,'create_time':123}},
            ]
            for i,e in enumerate(events,1):e.update(event=i,instance='one-instance')
            def save():
                (folder/'address-events.jsonl').write_text(''.join(json.dumps(e)+'\n' for e in events))
            dump=Mock()
            dump.identity.side_effect=lambda address:(0,0 if address==0x2000 else 123)
            dump.read.return_value=struct.pack('<QQQ',0x2000,0x2220,0x2220)
            with patch.object(audit_module,'DumpMemory',return_value=dump):
                save()
                self.assertTrue(audit_module.audit(folder)['address_chain_closed'])
                events[2]['source']=0x1110  # Same zero-filled memory, different raw address.
                events[3]['source']=0x1110
                save()
                self.assertFalse(audit_module.audit(folder)['address_chain_closed'])

    def test_duplicate_operation_begin_does_not_abort_or_corrupt_slots(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            mem = Memory()
            session = pinned_session('unused', 4321, folder, lambda *a: None, lambda s: None, memory=mem)
            session.base = 0x10000000
            session.send = Mock(return_value=True)
            session.refresh = Mock(return_value='')
            ret = session.base + 0x45678
            mem.blocks[ret] = A.pe_bytes(session.image, 0x45678, 1)
            mem.blocks[0x2000] = bytes(0x28)
            mem.blocks[0x3000] = bytes(0x28)
            session.provenance.create(0x2000, 'Q1', 1)

            # First MOVE operation_begin
            session.dispatch('MOVE', [1, 0x2000, 0x3000, 0x8000, ret])
            self.assertEqual(len(session.pending_ops), 1)

            # Duplicate MOVE operation_begin on same thread, same sp and ret
            session.dispatch('MOVE', [1, 0x2000, 0x3000, 0x8000, ret])
            # Should not create a second slot
            self.assertEqual(len(session.pending_ops), 1)

            # DONE arrives
            session.dispatch('DONE', [1, 0x8008, 0x3000, 40])
            self.assertIn(0x3000, session.provenance.live)

            # Duplicate DONE arrives for same slot 40: must not raise KeyError(40)!
            session.dispatch('DONE', [1, 0x8008, 0x3000, 40])
            events = [json.loads(x) for x in (folder/'address-events.jsonl').read_text().splitlines()]
            kinds = [e['kind'] for e in events]
            self.assertIn('duplicate_operation_begin', kinds)
            self.assertIn('unmapped_done', kinds)

    def test_conflict_records_identities_and_query(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            mem = Memory()
            session = pinned_session('unused', 4321, folder, lambda *a: None, lambda s: None, memory=mem)
            session.base = 0x10000000
            session.send = Mock(return_value=True)
            session.refresh = Mock(return_value='')
            # current entity at 0x2000, idle entity at 0x4000
            mem.blocks[0x2000] = bytes(0x28)  # pid=0, create_time=0
            idle_data = bytearray(0x28)
            struct.pack_into('<I', idle_data, 0x10, 0)
            struct.pack_into('<Q', idle_data, 0x18, 123456)
            mem.blocks[0x4000] = bytes(idle_data)
            # rbp-0x50 holds idle address
            rbp = 0x8050
            mem.blocks[rbp - 0x50] = struct.pack('<Q', 0x4000)
            session.provenance.create(0x2000, 'Q262', 1)

            session.dispatch('CONFLICT', [1, 0x2000, rbp, 0x6000, 0x7000])
            self.assertTrue(session.conflict.is_set())
            events = [json.loads(x) for x in (folder/'address-events.jsonl').read_text().splitlines()]
            conflicts = [e for e in events if e['kind'] == 'conflict']
            self.assertEqual(len(conflicts), 1)
            c = conflicts[0]
            self.assertEqual(c['current_identity']['pid'], 0)
            self.assertEqual(c['current_identity']['create_time'], 0)
            self.assertEqual(c['existing_identity']['create_time'], 123456)
            self.assertEqual(c['query'], 'Q262')

    def test_a7_trace_cdb_lines_replay_regression(self):
        """Replay exact cdb output lines from A7 trace around KeyError(41)."""
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            mem = Memory()
            session = pinned_session('unused', 59432, folder, lambda *a: None, lambda s: None, memory=mem)
            session.base = 0x7ff9bfb70000
            session.send = Mock(return_value=True)
            session.refresh = Mock(return_value='')
            ret = 0x7ff9bfbb745f
            mem.blocks[ret] = A.pe_bytes(session.image, ret - session.base, 1)
            # addresses from A7 trace
            source = 0x1898ab25d60
            dest1 = 0x1898a8eec80
            dest2 = 0x1898a8eeec0
            mem.blocks[source] = bytes(0x28)
            mem.blocks[dest1] = bytes(0x28)
            mem.blocks[dest2] = bytes(0x28)
            session.provenance.create(source, '59432-test:Q262', 59)

            # Replay lines through handle_line
            session.handle_line('AC MOVE 10e24 1898ab25d60 1898a8eec80 523357f2f8 7ff9bfbb745f')
            session.handle_line('AC MOVE 10e24 1898ab25d60 1898a8eec80 523357f2f8 7ff9bfbb745f')
            session.handle_line('AC DONE 10e24 523357f300 1898a8eec80 29')
            session.handle_line('AC DONE 10e24 523357f300 1898a8eeec0 29')

            self.assertIsNone(session.record.get('chain_error'))
            events = [json.loads(x) for x in (folder/'address-events.jsonl').read_text().splitlines()]
            ends = [e for e in events if e['kind'] == 'operation_end']
            self.assertEqual(len(ends), 1)
            self.assertEqual(ends[0]['destination'], dest1)


if __name__=='__main__':
    unittest.main()
