"""Opt-in, build-pinned address provenance tracing, using QueryTrace's transport.

No field-based provenance: only a watched raw address, completed native copy
operations, and live object generations create edges. All addresses are per run.
The target is paused while a sparse AC event is read; normal query events resume
inside cdb. Only an exhausted query arms the expensive conversion breakpoints.
"""
import ctypes as C
import hashlib
import json
import struct
import threading
import time
import uuid
from pathlib import Path

import QueryTrace as QT
from ProcessTrace import qpc, frequency

MAX_BUFFER = 8 * 1024**2
MAX_OBJECTS = 32
MAX_EVENTS = 4096
ACTIVE_SECONDS = 120
# First complete instruction at each verified RVA. Symbol/disassembly evidence is
# recorded separately; these bytes prevent silently using offsets on another build.
# 9549's 600-byte query body matches 9278 except external displacements.
# Held threads are created in this capture process, between real NtQSI returns.
NTQSI_HOLD = '.printf "QT N %x %x %x %x\\n", @$tid, @eax, @ebx, dwo(@rsp+0x20);\n'
SITES = {
    0x46158: '48895c2408', 0x461ec: '8bc8', 0x46325: '4183fe03',
    0x4638c: '488b4c2440', 0xb4a0: '48895c2410',
    0xa600: '48895c2418', 0x7450: '8b02', 0xac50: '48895c2408',
    0x8090: '48895c2410', 0xdd80: 'c70105000000',
    0x1966c: '4053', 0x34c00: '4c8b4108',
    0x42a9d: '33c0', 0x3e484: '48895c2408', 0x3e5cf: '488d4de0',
}

SITES_9549 = {
    0x4BCA8: '48895c2408', 0x4BD3C: '8bc8', 0x4BE75: '4183fe03',
    0x4BEDC: '488b4c2440', 0xB450:  '48895c2410',
    0xA590:  '48895c2418', 0x74A0:  '8b02', 0xABF0:  '48895c2408',
    0x8130:  '48895c2410', 0xDD30:  'c70105000000',
    0x1A3FC: '4053', 0x39460: '4c8b4108',
    0x48921: '33c0', 0x43384: '48895c2408', 0x434D3: '488d4de0',
}

# OS build 26200.9974 (installed 2026-11-11). Mapped from 9549 by public
# symbol name (+ the same offset inside each function); every function has
# the same length and differs only in up to 33 relocated-operand bytes, and
# all 15 site instructions match. Stride: _Destroy_range<ProcessDataUnit2>
# still steps 0x240.
SITES_384EE66E = {
    0x4E434: '48895c2408', 0x4E4C8: '8bc8', 0x4E601: '4183fe03',
    0x4E668: '488b4c2440', 0xB450:  '48895c2410',
    0xA590:  '48895c2418', 0x74A0:  '8b02', 0xABF0:  '48895c2408',
    0x8130:  '48895c2410', 0xDD30:  'c70105000000',
    0x1A3FC: '4053', 0x3A950: '4c8b4108',
    0x49A45: '33c0', 0x44424: '48895c2408', 0x44573: '488d4de0',
}

# OS build 26300.10248 (copied 2026-12-09). Mapped from 384ee66e the same way:
# public-symbol function (overloads by full signature) + the same offset. Each
# function has the same length; the query function disassembles identically
# apart from addresses (34 relocated-operand bytes), and all 15 site
# instructions match. Stride: _Destroy_range<ProcessDataUnit2> still steps 0x240.
SITES_DF207283 = {
    0x4F280: '48895c2408', 0x4F314: '8bc8', 0x4F44D: '4183fe03',
    0x4F4B4: '488b4c2440', 0xB660:  '48895c2410',
    0xA670:  '48895c2418', 0x7570:  '8b02', 0xACD0:  '48895c2408',
    0x8200:  '48895c2410', 0xE0A0:  'c70105000000',
    0x1A76C: '4053', 0x3B5F0: '4c8b4108',
    0x4A6D5: '33c0', 0x450C4: '48895c2408', 0x45213: '488d4de0',
}

BUILDS = {
    '829263f58610a9ff013b41f32ecad6a21e9de1631074039de6c20548d3515dce': {
        'sites': SITES,
        'enter': 0x46158, 'ntqsi': 0x461ec, 'exit': 0x46325, 'return': 0x4638c,
        'convert': 0xb4a0, 'copy': 0xa600, 'move': 0x7450, 'assign': 0xac50,
        'destroy': 0x8090, 'default': 0xdd80, 'free_buffer': 0x1966c,
        'swap': 0x34c00, 'vector': 0x42a9d, 'aggregate': 0x3e484, 'conflict': 0x3e5cf,
        'stride': 0x220,
    },
    '0cc75ace69fef8f512c6efa2e6ac9b4257f8c450302e45b76de441a608fb3867': {
        'sites': SITES_9549,
        'enter': 0x4BCA8, 'ntqsi': 0x4BD3C, 'exit': 0x4BE75, 'return': 0x4BEDC,
        'convert': 0xB450, 'copy': 0xA590, 'move': 0x74A0, 'assign': 0xABF0,
        'destroy': 0x8130, 'default': 0xDD30, 'free_buffer': 0x1A3FC,
        'swap': 0x39460, 'vector': 0x48921, 'aggregate': 0x43384, 'conflict': 0x434D3,
        'stride': 0x240,
    },
    '384ee66ec149bee18cbea1a5ee872e30ea3f3642a31a183d6704670a85a994e6': {
        'sites': SITES_384EE66E,
        'enter': 0x4E434, 'ntqsi': 0x4E4C8, 'exit': 0x4E601, 'return': 0x4E668,
        'convert': 0xB450, 'copy': 0xA590, 'move': 0x74A0, 'assign': 0xABF0,
        'destroy': 0x8130, 'default': 0xDD30, 'free_buffer': 0x1A3FC,
        'swap': 0x3A950, 'vector': 0x49A45, 'aggregate': 0x44424, 'conflict': 0x44573,
        'stride': 0x240,
    },
    'df207283f42f4727439d75a3f97ed2d4f59b771333317dbb4935a8bd665d7170': {
        'sites': SITES_DF207283,
        'enter': 0x4F280, 'ntqsi': 0x4F314, 'exit': 0x4F44D, 'return': 0x4F4B4,
        'convert': 0xB660, 'copy': 0xA670, 'move': 0x7570, 'assign': 0xACD0,
        'destroy': 0x8200, 'default': 0xE0A0, 'free_buffer': 0x1A76C,
        'swap': 0x3B5F0, 'vector': 0x4A6D5, 'aggregate': 0x450C4, 'conflict': 0x45213,
        'stride': 0x240,
    },
}


class Memory:
    def __init__(self, pid):
        self.k = C.WinDLL('kernel32', use_last_error=True)
        self.k.OpenProcess.argtypes = [C.c_uint32, C.c_bool, C.c_uint32]
        self.k.OpenProcess.restype = C.c_void_p
        self.k.ReadProcessMemory.argtypes = [C.c_void_p, C.c_void_p, C.c_void_p,
                                            C.c_size_t, C.POINTER(C.c_size_t)]
        self.k.GetProcessTimes.argtypes = [C.c_void_p] + [C.c_void_p]*4
        self.k.CloseHandle.argtypes = [C.c_void_p]
        self.k.CheckRemoteDebuggerPresent.argtypes = [C.c_void_p, C.POINTER(C.c_int)]
        self.handle = self.k.OpenProcess(0x1410, False, pid)
        if not self.handle:
            raise C.WinError(C.get_last_error())
        values = [C.c_uint64() for _ in range(4)]
        if not self.k.GetProcessTimes(self.handle, *[C.byref(v) for v in values]):
            self.close()
            raise C.WinError(C.get_last_error())
        self.created = values[0].value

    def debugger(self):
        value = C.c_int()
        if not self.k.CheckRemoteDebuggerPresent(self.handle, C.byref(value)):
            raise C.WinError(C.get_last_error())
        return bool(value.value)

    def read(self, address, size):
        if not 0 < size <= MAX_BUFFER:
            raise ValueError('memory read bound')
        data, count = C.create_string_buffer(size), C.c_size_t()
        if not self.k.ReadProcessMemory(self.handle, address, data, size, C.byref(count)) or count.value != size:
            raise C.WinError(C.get_last_error())
        return data.raw

    def u64(self, address):
        return int.from_bytes(self.read(address, 8), 'little')

    def close(self):
        if self.handle:
            self.k.CloseHandle(self.handle)
            self.handle = None


def pe_bytes(image, rva, size):
    pe = struct.unpack_from('<I', image, 0x3c)[0]
    count = struct.unpack_from('<H', image, pe+6)[0]
    optional = struct.unpack_from('<H', image, pe+20)[0]
    for n in range(count):
        at = pe+24+optional+n*40
        virtual_size, start, raw_size, raw = struct.unpack_from('<IIII', image, at+8)
        if start <= rva and rva+size <= start+min(virtual_size, raw_size):
            return image[raw+rva-start:raw+rva-start+size]
    raise ValueError(f'RVA outside backed section: {rva:x}')


def walk_records(data):
    """Return the actual NextEntryOffset walk; refuse truncated or cyclic headers."""
    offset = 0
    records = []
    while len(records) < 8192:
        if offset+0x100 > len(data):
            raise ValueError(f'incomplete header at {offset:x}')
        step = struct.unpack_from('<I', data, offset)[0]
        pid = struct.unpack_from('<Q', data, offset+0x50)[0]
        created = struct.unpack_from('<Q', data, offset+0x20)[0]
        records.append({'offset': offset, 'next': step, 'pid': pid, 'create_time': created})
        if step == 0:
            return records
        if step < 0x100:
            raise ValueError(f'invalid NextEntryOffset {step:x}')
        offset += step
    raise ValueError('record count bound')


class Provenance:
    """Address generations survive copies, but never destruction or overwrite."""
    def __init__(self):
        self.live = {}
        self.generation = 0

    def retire(self, address):
        return self.live.pop(address, None)

    def create(self, address, query, edge):
        self.generation += 1
        node = {'address': hex(address), 'generation': self.generation,
                'query': query, 'edge': edge}
        self.live[address] = node
        return node


class Session(QT.Session):
    def __init__(self, cdb, pid, folder, write_json, finished, memory=None, *,
                 induce_queries=0, growth_threads=80, warmup_queries=1):
        super().__init__(cdb, pid, folder, write_json, finished)
        self.induce_queries = induce_queries
        self.growth_threads = growth_threads if induce_queries else 0
        self.warmup_left = warmup_queries if induce_queries else 0
        self.induce_left = induce_queries
        self.inducing_tids = set()
        self.queries_induced = 0
        self.induce_finished = threading.Event()
        self.held = []
        self.growth_threads_live = []
        self.saved_buffers = 0
        self.memory = memory or Memory(pid)
        if self.memory.debugger():
            raise RuntimeError('target already has a debugger')
        self.instance = f'{pid}-{self.memory.created:x}-{uuid.uuid4().hex[:12]}'
        self.record.update(classification='address_chain', instance=self.instance,
                           creation_filetime=self.memory.created, acceptance='incomplete',
                           qpc_frequency=frequency(),query_clock='host receipt QPC; debugger latency unbounded')
        self.image = QT.DLL.read_bytes()
        sha = hashlib.sha256(self.image).hexdigest()
        if sha not in BUILDS:
            raise RuntimeError(f'Unsupported DLL hash: {sha}')
        self.build = BUILDS[sha]
        self.record['dll_sha256'] = sha
        for rva, expected in self.build['sites'].items():
            if pe_bytes(self.image, rva, len(bytes.fromhex(expected))).hex() != expected:
                raise RuntimeError(f'file instruction mismatch at {rva:x}')
        self.base = None
        self.sequence = self.query_number = 0
        self.provenance = Provenance()
        self.raw = {}
        self.pending_ops = {}
        self._bp_conditions = {}
        self.vectors = {}
        self.active_since = None
        self.conflict = threading.Event()
        self.complete = threading.Event()
        self.event_lock = threading.Lock()
        self.markers['H'] = threading.Event()

    def event(self, kind, **fields):
        with self.event_lock:
            self.sequence += 1
            row = {'event': self.sequence, 'time': QT.timestamp(), 'instance': self.instance,
                   'kind': kind, **fields}
            with (self.folder/'address-events.jsonl').open('a', encoding='utf-8') as stream:
                stream.write(json.dumps(row)+'\n')
            return row

    def prepare_scripts(self):
        path = self.folder.resolve().as_posix()
        if any(c in path for c in ' "\'`;'):
            raise ValueError('cdb evidence path contains unsupported characters')
        scripts = self.folder/'cdb'
        scripts.mkdir(exist_ok=True)
        init = scripts/'init.cdb'
        init.write_text('.echo QT ATTACHED\nsxn av\nsxn eh\nsxi out\n'
                        '.printf "AC READY %p\\n", TaskManagerDataLayer\n', encoding='ascii')
        return init

    def bp(self, number, rva, kind, regs, condition=None):
        values = ', '.join(['@$tid'] + regs)
        command = f'.printf "AC {kind} ' + ' '.join(['%I64x']*(len(regs)+1)) + f'\\n", {values}'
        if condition:
            command = f'.if ({condition}) {{ {command} }} .else {{ gc }}'
        # cdb consumes one escape layer inside a quoted breakpoint command. Keep
        # printf in a script so its newline cannot become a space before symbols.
        scripts = self.folder/'cdb'
        scripts.mkdir(exist_ok=True)
        path = scripts/f'event-{number}.cdb'
        path.write_text(command+'\n',encoding='ascii')
        return f'bp{number} {self.base+rva:x} "$$><{path.resolve().as_posix()}"\n'

    def ready(self, base):
        self.base = base
        checked = []
        for rva, expected in self.build['sites'].items():
            actual = self.memory.read(base+rva, len(bytes.fromhex(expected))).hex()
            checked.append({'rva': hex(rva), 'expected': expected, 'actual': actual})
            if actual != expected:
                raise RuntimeError(f'in-memory instruction mismatch at {rva:x}')
        self.write_json(self.folder/'verified-sites.json', checked)
        self.event('verified', base=hex(base), sites=checked)
        d = (self.folder/'cdb').resolve().as_posix()
        scripts = dict(QT.SCRIPTS)
        scripts['ntqsi.cdb'] = self.ntqsi_text()
        scripts['exit.cdb'] = '.printf "QT X %x %x %p %p\\n", @$tid, @r14d, @rcx, @rbx; ' \
            '.if (@r14d==4) { .printf "AC SEED %I64x %I64x %I64x %I64x %I64x\\n", @$tid, @rcx, @rbx, qwo(@rsp+0x38), @rdi } .else { gc }\n'
        for name, content in scripts.items():
            (self.folder/'cdb'/name).write_text(content, encoding='ascii')
        b = self.build
        commands = ''.join(f'bp{i} {base+rva:x} "$$><{d}/{name}.cdb"\n' for i,rva,name in
                           [(0,b['enter'],'enter'),(1,b['ntqsi'],'ntqsi'),
                            (2,b['exit'],'exit'),(3,b['return'],'return')])
        commands += self.bp(20, b['conflict'], 'CONFLICT', ['@rbx','@rbp','@rdi','@r14'])
        self.record['status'] = 'tracing'
        self.send(commands+'g\n')
        self.save()

    def ntqsi_text(self):
        # Holding the breakpoint lets the host add threads before the retry.
        # The ordinary script resumes inside cdb and cannot time that growth.
        return NTQSI_HOLD if self.induce_queries else QT.SCRIPTS['ntqsi.cdb']

    def release_growth(self):
        held, self.held = self.held, []
        for event in held:
            event.set()
        live, self.growth_threads_live = self.growth_threads_live, []
        for thread in live:
            thread.join(timeout=1)

    def _grow(self, tid, call_index):
        if len(self.held) >= max(1, self.induce_queries)*2:
            return
        event = threading.Event()
        def park():
            event.wait()
        threads = [threading.Thread(target=park, name='flatline-induce', daemon=True)
                   for _ in range(self.growth_threads)]
        for thread in threads:
            thread.start()
        self.held.append(event)
        self.growth_threads_live.extend(threads)
        self.event('induce_growth', tid=tid, call=call_index, added=len(threads), groups=len(self.held))

    def detach(self, timeout=20):
        self.release_growth()
        super().detach(timeout)

    def query_event(self, kind, values):
        tid = values[0]
        if self.induce_queries and kind == 'R':
            self.inducing_tids.discard(tid)
            if self.queries_induced and self.induce_left == 0 and not self.inducing_tids:
                self.induce_finished.set()
        received = qpc()
        if kind == 'R' and tid in self.open:
            self.open[tid]['return_received_qpc'] = received
        super().query_event(kind, values)
        if kind == 'E':
            self.query_number += 1
            self.open[tid]['query'] = f'{self.instance}:Q{self.query_number}'
            self.open[tid]['entry_received_qpc'] = received
            if self.induce_queries:
                if self.warmup_left:
                    self.warmup_left -= 1
                    self.open[tid]['induce'] = False
                elif self.induce_left:
                    self.induce_left -= 1
                    self.open[tid]['induce'] = True
                    self.inducing_tids.add(tid)
                    self.queries_induced += 1
                else:
                    self.open[tid]['induce'] = False
        elif kind == 'N':
            self.open[tid]['calls'][-1]['received_qpc'] = received
            if self.induce_queries:
                try:
                    invocation = self.open.get(tid)
                    if invocation and invocation.get('induce') and values[1] == 0xC0000004:
                        if len(invocation['calls'])-1 < 2:
                            self._grow(tid, len(invocation['calls'])-1)
                finally:
                    if not self.send('g\n'):
                        raise RuntimeError('failed to resume after NtQuerySystemInformation breakpoint')
        if self.induce_queries and kind == 'X' and values[1] == 4 and tid in self.inducing_tids:
            self.induce_left = 0

    def finish_invocation(self, invocation):
        super().finish_invocation(invocation)
        if invocation.get('r14') == 4:
            if 'output_vector' in invocation:
                invocation['published_buffer'] = list(struct.unpack('<QQQ',
                    self.memory.read(invocation['output_vector'],24)))
            self.event('query_return', **invocation)

    def handle_line(self, text):
        try:
            self.process_line(text)
        except Exception as exc:
            self.record['chain_error'] = repr(exc)
            try:
                self.event('incomplete', reason=repr(exc))
                self.save()
            except OSError:
                pass  # A full/unavailable evidence drive must not strand cdb.
            finally:
                # Keep the stdout reader alive so detach acknowledgements can
                # still arrive, including when a QT return memory read fails.
                threading.Thread(target=self.detach, daemon=True).start()

    def process_line(self, text):
        clean = QT.PROMPTS.sub('', text)
        # Keep raw query markers too: the legacy logger intentionally discards them.
        if clean.startswith('QT ') and clean.split()[1] in ('E','N','X','T','R'):
            self.log(clean)
        if not clean.startswith('AC '):
            return super().handle_line(text)
        self.log(clean)
        with self.lock:
            self.at_prompt = False
        _, kind, *parts = clean.split()
        values = [int(x.replace('`',''),16) for x in parts]
        if kind == 'READY':
            self.ready(values[0])
            return
        try:
            self.dispatch(kind, values)
        except Exception as exc:
            self.event('event_error', kind=kind, text=text, reason=repr(exc))
            self.record['last_event_error'] = repr(exc)
            try:
                self.save()
            except OSError:
                pass
            with self.lock:
                if self.at_prompt:
                    self.send('g\n')

    def identity(self, address):
        data = self.memory.read(address, 0x28)
        return {'pid': struct.unpack_from('<I',data,0x10)[0],
                'create_time': struct.unpack_from('<Q',data,0x18)[0], 'header': data.hex()}

    def refresh(self):
        live, raw = list(self.provenance.live), list(self.raw)
        if len(live)>MAX_OBJECTS or self.sequence>MAX_EVENTS:
            raise RuntimeError('address/event budget exhausted')
        condition = lambda reg, addresses: ' | '.join(f'({reg}=={a:x})' for a in addresses) or '0'
        b = self.build
        commands = ''

        def maybe_bp(number, rva, kind, regs, cond=None):
            if self._bp_conditions.get(number) != cond:
                self._bp_conditions[number] = cond
                return self.bp(number, rva, kind, regs, cond)
            return ''

        commands += maybe_bp(10, b['convert'], 'CONVERT', ['@rcx', '@r9', '@rsp', 'qwo(@rsp)'], condition('@rcx', raw))
        for number, rva, kind in [(11, b['copy'], 'COPY'), (12, b['move'], 'MOVE'), (13, b['assign'], 'ASSIGN')]:
            cond = f'({condition("@rdx", live)}) | ({condition("@rcx", live)})'
            commands += maybe_bp(number, rva, kind, ['@rdx', '@rcx', '@rsp', 'qwo(@rsp)'], cond)
        for number, rva, kind in [(14, b['destroy'], 'DESTROY'), (15, b['default'], 'DEFAULT')]:
            commands += maybe_bp(number, rva, kind, ['@rcx', 'qwo(@rsp)'], condition('@rcx', live))
        begins = [x['begin'] for x in self.raw.values()]
        commands += maybe_bp(16, b['free_buffer'], 'FREE_BUFFER', ['@rcx', 'qwo(@rcx)', 'qwo(@rsp)'], condition('qwo(@rcx)', begins))
        commands += maybe_bp(17, b['swap'], 'SWAP', ['@rcx', '@rdx', '@rsp', 'qwo(@rsp)'])
        commands += maybe_bp(18, b['vector'], 'VECTOR', ['@rsi'])
        commands += maybe_bp(19, b['aggregate'], 'AGGREGATE', ['@rcx', '@rdx', '@rsp'])
        return commands

    def _all_pending_ops(self):
        for v in self.pending_ops.values():
            if isinstance(v, list):
                yield from v
            else:
                yield v

    def arm_return(self, operation):
        ret = operation['return']
        expected = pe_bytes(self.image, ret-self.base, 1)
        actual = self.memory.read(ret, 1)
        # A return site already used by another tracked call has an int3 byte.
        all_pending = list(self._all_pending_ops())
        if actual != expected and not (actual == b'\xcc' and any(p['return']==ret for p in all_pending)):
            raise RuntimeError(f'return instruction mismatch: {ret:x}')
        existing_slot = next((s for s, p in self.pending_ops.items()
                              if (p['return']==ret if isinstance(p, dict) else any(it['return']==ret for it in p))), None)
        if existing_slot is not None:
            slot = existing_slot
            operation['slot'] = slot
            if not isinstance(self.pending_ops[slot], list):
                self.pending_ops[slot] = [self.pending_ops[slot]]
            self.pending_ops[slot].append(operation)
            return
        slot = next((n for n in range(40,72) if n not in self.pending_ops), None)
        if slot is None:
            raise RuntimeError('pending operation bound')
        operation['slot'] = slot
        self.pending_ops[slot] = operation
        self.send(self.bp(slot,ret-self.base,'DONE',['@rsp','@rax',f'{slot:x}'],
                          f'(@$tid=={operation["tid"]:x}) & (@rsp=={operation["sp"]+8:x})'))

    def map_snapshot(self, address):
        head = self.memory.u64(address+8)
        count = self.memory.u64(address+16)
        if count > 8192:
            raise ValueError('map size bound')
        node = self.memory.u64(head)
        found = []
        visited = set()
        while node != head:
            if node in visited or len(visited) >= 8192:
                raise ValueError('map walk bound')
            visited.add(node)
            if node+0x20 in self.provenance.live:
                found.append(self.provenance.live[node+0x20])
            node = self.memory.u64(node)
        return {'address':hex(address),'head':hex(head),'size':count,'tracked':found}

    def vector_snapshot(self, address):
        begin,end,capacity = struct.unpack('<QQQ',self.memory.read(address,24))
        stride = self.build.get('stride', 0x240 if self.build.get('sites') == SITES_9549 else 0x220)
        if not begin <= end <= capacity or (end-begin)%stride or end-begin > MAX_BUFFER:
            raise ValueError('vector bounds')
        found = [self.provenance.live[a] for a in range(begin,end,stride) if a in self.provenance.live]
        return {'address':hex(address),'begin':hex(begin),'end':hex(end),'capacity':hex(capacity),'tracked':found}

    def _store_exhausted(self, invocation, tid, begin, end, capacity, out, data, tail, reason):
        """Save a failed query buffer without treating a non-zero tail as provenance."""
        if self.saved_buffers >= 4 and not (tail and tail['pid']==0 and tail['create_time']==0):
            self.event('exhausted_buffer', query=invocation['query'], tid=tid, begin=begin, end=end,
                       tail=tail, reason=reason or 'buffer save limit')
            return None
        self.saved_buffers += 1
        file = f'query-{self.query_number}-buffer.bin'
        (self.folder/file).write_bytes(data)
        stored = {'file': file, 'sha256': hashlib.sha256(data).hexdigest()}
        if not (tail and tail['pid']==0 and tail['create_time']==0):
            self.event('exhausted_buffer', query=invocation['query'], tid=tid, begin=begin, end=end,
                       capacity=capacity, output_vector=out, tail=tail, buffer_file=file,
                       sha256=stored['sha256'], reason=reason, calls=invocation['calls'])
        return stored

    def dispatch(self, kind, values):
        tid,*v = values
        commands = ''
        if kind == 'SEED':
            begin,end,capacity,out = v
            invocation = self.open.get(tid)
            if not invocation or len(invocation['calls'])!=3 or any(c['status']!=0xc0000004 for c in invocation['calls']):
                raise ValueError('exhausted query without three captured mismatches')
            size = end-begin
            query = invocation['query']
            if size <= 0 or size > MAX_BUFFER:
                self.event('exhausted_buffer', query=query, tid=tid, begin=begin, end=end,
                           reason='buffer bounds')
            else:
                data = self.memory.read(begin, size)
                try:
                    records = walk_records(data)
                except ValueError as exc:
                    self._store_exhausted(invocation, tid, begin, end, capacity, out, data, None, str(exc))
                else:
                    tail = records[-1]
                    invocation['tail'] = dict(tail, records=len(records))
                    invocation['output_vector'] = out
                    ghost = tail['pid']==0 and tail['create_time']==0
                    stored = self._store_exhausted(invocation, tid, begin, end, capacity, out, data,
                                                   invocation['tail'], None)
                    if ghost:
                        if self.active_since is not None:
                            raise RuntimeError('second anomalous query; retain first attempt as incomplete')
                        self.active_since = time.monotonic()
                        self.induce_left = 0
                        if stored:
                            address = begin+tail['offset']
                            seed = self.event('raw_record', query=query, tid=tid, begin=begin, end=end,
                                              capacity=capacity, output_vector=out, address=address, tail=tail,
                                              records=len(records), buffer_file=stored['file'],
                                              sha256=stored['sha256'],
                                              header=data[tail['offset']:tail['offset']+0x100].hex(),
                                              calls=invocation['calls'])
                            self.raw[address] = {'begin': begin, 'query': query, 'edge': seed['event']}
                            commands = self.refresh()
        elif kind in ('CONVERT','COPY','MOVE','ASSIGN'):
            source,dest,sp,ret = v
            # Detect duplicate operation_begin if already in flight on this thread with same sp and ret
            all_pending = list(self._all_pending_ops())
            if any(p['tid'] == tid and p['sp'] == sp and p.get('return') == ret for p in all_pending):
                self.event('duplicate_operation_begin', tid=tid, source=source, destination=dest,
                           sp=sp, return_address=hex(ret), operation=kind)
                self.send('g\n')
                return
            origin = self.raw.get(source) if kind=='CONVERT' else self.provenance.live.get(source)
            old = self.provenance.retire(dest)
            operation = dict(tid=tid,source=source,destination=dest,sp=sp,return_address=hex(ret),
                             operation=kind,origin=origin,retired=old)
            row = self.event('operation_begin',**operation)
            if origin:
                operation.update(event=row['event'], **{'return':ret})
                self.arm_return(operation)
            commands = self.refresh()
        elif kind == 'DONE':
            sp,result,slot = v
            op = None
            if slot in self.pending_ops:
                entry = self.pending_ops[slot]
                if isinstance(entry, list):
                    for idx, candidate in enumerate(entry):
                        if candidate['tid'] == tid and sp == candidate['sp'] + 8:
                            op = entry.pop(idx)
                            break
                    if not entry:
                        del self.pending_ops[slot]
                elif entry['tid'] == tid and sp == entry['sp'] + 8:
                    op = self.pending_ops.pop(slot)
                else:
                    op = self.pending_ops.pop(slot)
            if op is None:
                for s, entry in list(self.pending_ops.items()):
                    if isinstance(entry, list):
                        for idx, candidate in enumerate(entry):
                            if candidate['tid'] == tid and sp == candidate['sp'] + 8:
                                op = entry.pop(idx)
                                slot = s
                                break
                        if not entry:
                            self.pending_ops.pop(s, None)
                        if op:
                            break
                    elif entry['tid'] == tid and sp == entry['sp'] + 8:
                        op = self.pending_ops.pop(s)
                        slot = s
                        break
            if op is None:
                self.event('unmapped_done', tid=tid, sp=sp, result=result, slot=slot)
                self.send(f'bc {slot}\n')
                self.send('g\n')
                return

            if tid != op['tid'] or sp != op['sp']+8:
                self.event('return_context_mismatch', tid=tid, sp=sp, expected_tid=op['tid'], expected_sp=op['sp']+8)

            commands = ''
            if slot not in self.pending_ops:
                commands = f'bc {slot}\n'
            if op['operation']=='SWAP':
                after = [self.map_snapshot(x) for x in op['maps']]
                self.event('cache_swap_end',operation_event=op['event'],before=op['before'],after=after)
            else:
                if (op['operation']=='CONVERT' and result & 0xffffffff) or (op['operation']!='CONVERT' and result!=op['destination']):
                    self.event('operation_failed', operation=op['operation'], result=result, expected=op['destination'])
                else:
                    try:
                        identity = self.identity(op['destination'])
                        if identity['pid'] or identity['create_time']:
                            self.event('identity_changed', destination=op['destination'], identity=identity)
                        else:
                            row = self.event('operation_end',operation_event=op['event'],operation=op['operation'],
                                             query=op['origin']['query'],source=op['source'],destination=op['destination'],
                                             parent=op['origin']['edge'],tid=tid,result=result,identity=identity)
                            node = self.provenance.create(op['destination'],op['origin']['query'],row['event'])
                            self.event('object_live',**node)
                    except Exception as exc:
                        self.event('operation_identity_error', error=repr(exc))
            commands += self.refresh()
            self.send(commands+'g\n')
            return
        elif kind in ('DESTROY','DEFAULT'):
            address,ret = v
            self.event('lifetime_end',reason=kind,address=address,tid=tid,caller=hex(ret),
                       retired=self.provenance.retire(address))
            commands = self.refresh()
        elif kind == 'FREE_BUFFER':
            vector,begin,ret = v
            ended = [a for a,item in self.raw.items() if item['begin']==begin]
            self.event('buffer_lifetime_end',vector=vector,begin=begin,records=ended,caller=hex(ret))
            for a in ended:
                del self.raw[a]
            commands = self.refresh()
        elif kind == 'SWAP':
            left,right,sp,ret = v
            before = [self.map_snapshot(x) for x in (left,right)]
            if any(s['tracked'] for s in before):
                row = self.event('cache_swap_begin',tid=tid,caller=hex(ret),before=before)
                self.arm_return({'operation':'SWAP','tid':tid,'sp':sp,'return':ret,
                                 'maps':[left,right],'before':before,'event':row['event']})
        elif kind in ('VECTOR','AGGREGATE'):
            vector = v[0] if kind=='VECTOR' else v[1]
            try:
                snapshot = self.vector_snapshot(vector)
            except ValueError as exc:
                self.event('vector_unreadable', kind=kind, tid=tid, context=v, reason=str(exc))
            else:
                self.event(kind.lower(),tid=tid,vector=snapshot,context=v)
                if kind=='AGGREGATE':
                    self.vectors[tid] = snapshot
        elif kind == 'CONFLICT':
            current,rbp,end,manager = v
            idle = self.memory.u64(rbp-0x50)
            current_id,idle_id = self.identity(current),self.identity(idle)
            origin = self.provenance.live.get(current)
            if not origin:
                for addr, node in self.provenance.live.items():
                    try:
                        nid = self.identity(addr)
                        if nid['pid'] == current_id['pid'] and nid['create_time'] == current_id['create_time']:
                            origin = node
                            break
                    except Exception:
                        pass
            vector = self.vectors.get(tid)
            buffer_info = None
            if origin:
                for raw_addr, raw_item in self.raw.items():
                    if raw_item.get('query') == origin.get('query'):
                        buffer_info = raw_item
                        break
            query_str = origin['query'] if origin else (f"{self.instance}:Q{self.query_number}" if self.query_number else None)
            row = self.event('conflict',tid=tid,current=current,current_identity=current_id,
                             existing=idle,existing_identity=idle_id,manager=manager,vector_end=end,
                             vector=vector,origin=origin,query=query_str,
                             raw_buffer=buffer_info,
                             rva=hex(self.build['conflict']),expected_hresult='0x8007139f')
            self.record.update(conflict_event=row['event'],conflict_query=row['query'],
                               conflict_identities={
                                   'current': current_id,
                                   'existing': idle_id
                               },
                               acceptance='incomplete; conflict captured, independent audit and freeze pending')
            self.conflict.set()
            # Exact native mismatch branch, not an unrelated same-code debug string.
            self.send('bc *\nsxi out\nkn 40\n~*kn 16\n'
                      f'.dump /ma {self.folder.resolve().as_posix()}/Taskmgr-origin.dmp\n.echo QT D\n')
            self.save()
            return
        else:
            raise ValueError(f'unknown event {kind}')
        self.send(commands+'g\n')

    def watchdog(self):
        while self.process.poll() is None and not self.stopping:
            time.sleep(.5)
            if self.active_since and time.monotonic()-self.active_since > ACTIVE_SECONDS and not self.conflict.is_set():
                self.record['chain_error'] = 'active tracing time budget exhausted'
                self.event('incomplete',reason=self.record['chain_error'])
                self.detach()
                return
            with self.lock:
                stuck = self.at_prompt and time.monotonic()-self.prompt_since >= QT.STUCK_SECONDS
            if stuck:
                # Pipe prompts survive `g`. A non-breaking probe distinguishes a
                # stopped debugger from a healthy target with no new events.
                self.markers['H'].clear()
                self.send('.echo QT H\n')
                if self.markers['H'].wait(.5):
                    self.record['unexpected_break'] = QT.timestamp()
                    self.detach()
                    return
                with self.lock:
                    self.at_prompt = False
