import sys
import unittest
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from FlatlineDetection import FlatlineDetector, empty_chart

def empty_graph(dark=False):
    image = np.full((50,75,3),32 if dark else 255,np.uint8)
    image[0,:,:] = image[-1,:,:] = 128
    image[:,0,:] = image[:,-1,:] = 128
    return image

def graph(level=20, wave=False):
    image=np.full((50,75,3),255,np.uint8)
    heights=[level+(int(6*np.sin(x*.6)) if wave else 0) for x in range(75)]
    for x,y in enumerate(heights):
        image[y:,x]=(240,220,180)
        image[y,x]=(190,135,0)
    return image

class DetectionTests(unittest.TestCase):
    def sequence(self, detector, aggregate, moving=True, start=0, end=42):
        results=[]
        for t in range(start,end,2):
            cores=graph(15+(t%8) if moving else 15,wave=True)
            results.append(detector.observe(t,aggregate(t),cores))
        return results

    def test_flat_with_live_cores_triggers_once_after_30_seconds(self):
        results=self.sequence(FlatlineDetector(),lambda t:graph())
        self.assertEqual([i*2 for i,r in enumerate(results) if r['alert']],[30])

    def test_whole_page_frozen_does_not_trigger(self):
        self.assertFalse(any(r['alert'] for r in self.sequence(FlatlineDetector(),lambda t:graph(),False)))

    def test_normal_wave_does_not_trigger(self):
        self.assertFalse(any(r['alert'] for r in self.sequence(FlatlineDetector(),lambda t:graph(wave=True))))

    def test_flat_but_changing_level_does_not_trigger(self):
        self.assertFalse(any(r['alert'] for r in self.sequence(FlatlineDetector(),lambda t:graph(10+t%12))))

    def test_one_pixel_low_load_wave_does_not_trigger(self):
        def low_load(t):
            image = graph(46)
            for x in range(75):
                if (x+t//2) % 4 < 2:
                    image[45:,x] = image[46:,x][0]
            return image
        results = self.sequence(FlatlineDetector(),low_load,end=90)
        self.assertTrue(all(r['state']=='normal' and not r['alert'] for r in results))

    def test_flat_line_moving_one_pixel_does_not_trigger(self):
        results = self.sequence(FlatlineDetector(),lambda t:graph(44+(t//2)%2),end=90)
        self.assertFalse(any(r['alert'] for r in results))

    def test_one_pixel_activity_restarts_full_confirmation(self):
        detector = FlatlineDetector()
        self.sequence(detector,lambda t:graph(44),end=30)
        result = detector.observe(30,graph(45),graph(wave=True))
        self.assertEqual(result['state'],'normal')
        results = self.sequence(detector,lambda t:graph(45),start=32,end=66)
        self.assertEqual([32+i*2 for i,r in enumerate(results) if r['alert']],[62])

    def test_capture_gap_resets_confirmation(self):
        detector=FlatlineDetector()
        self.sequence(detector,lambda t:graph(),end=28)
        result=detector.observe(50,graph(),graph(wave=True))
        self.assertFalse(result['alert']);self.assertEqual(result['seconds'],0)

    def test_blank_capture_is_invalid(self):
        r=FlatlineDetector().observe(0,np.full((50,75,3),255,np.uint8),graph())
        self.assertEqual(r['state'],'invalid');self.assertFalse(r['alert'])

    def test_recovery_rearms(self):
        detector=FlatlineDetector()
        self.sequence(detector,lambda t:graph())
        self.sequence(detector,lambda t:graph(wave=True),start=42,end=56)
        results=self.sequence(detector,lambda t:graph(),start=56,end=96)
        self.assertEqual(sum(r['alert'] for r in results),1)

    def empty_sequence(self, cpu=8, moving=True, dark=False):
        detector = FlatlineDetector()
        return [detector.observe(t,empty_graph(dark),graph(15+t%8 if moving else 15,wave=True),cpu)
                for t in range(0,42,2)]

    def test_framed_empty_aggregate_with_busy_cpu_and_live_cores_alerts(self):
        for dark in (False, True):
            results = self.empty_sequence(dark=dark)
            self.assertEqual([i*2 for i,r in enumerate(results) if r['alert']],[30])
            self.assertEqual(results[-1]['detector_kind'],'empty_aggregate')

    def test_empty_aggregate_requires_independent_current_activity(self):
        for cpu in (None,float('nan'),101):
            results = self.empty_sequence(cpu=cpu)
            self.assertTrue(all(r['state']=='invalid' and not r['alert'] for r in results))
        for cpu in (0,.49,1.99,4.5):
            results = self.empty_sequence(cpu=cpu)
            self.assertTrue(all(r['state']=='idle_floor_uncorroborated' and not r['alert'] for r in results))

    def test_floor_flat_curve_requires_corroboration(self):
        detector = FlatlineDetector()
        # graph(46) produces height 44.0 on 46px inner height (within bottom 2 pixels)
        results = [detector.observe(t, graph(46), graph(15+t%8, wave=True), 2.5) for t in range(0, 42, 2)]
        self.assertTrue(all(r['state'] == 'idle_floor_uncorroborated' and not r['alert'] for r in results))

    def test_full_load_pinned_at_top_does_not_alert(self):
        # Sustained near-100% load: the total line sits in the top 2 pixels while
        # per-core charts still wiggle. Without native 0x8007139F this is real load.
        for level in (0, 2, 4):
            for cpu in (None, float('nan'), 31.0, 70.0, 99.0):
                detector = FlatlineDetector()
                results = [detector.observe(t, graph(level), graph(2+t%4, wave=True), cpu) for t in range(0, 90, 2)]
                self.assertTrue(all(r['state'] == 'ceiling_uncorroborated' and not r['alert'] for r in results),
                                (level, cpu))

    def test_top_flat_curve_alerts_with_native_signal_or_low_cpu(self):
        for kwargs, cpu in (({'native_corroborated': True}, 99.0), ({}, 12.0)):
            detector = FlatlineDetector()
            results = [detector.observe(t, graph(0), graph(15+t%8, wave=True), cpu, **kwargs) for t in range(0, 42, 2)]
            self.assertEqual([i*2 for i,r in enumerate(results) if r['alert']], [30])

    def test_just_below_ceiling_band_keeps_visual_trigger(self):
        detector = FlatlineDetector()
        results = [detector.observe(t, graph(5), graph(15+t%8, wave=True), 95.0) for t in range(0, 42, 2)]
        self.assertEqual([i*2 for i,r in enumerate(results) if r['alert']], [30])

    def test_floor_flat_curve_with_native_signal_alerts(self):
        detector = FlatlineDetector()
        results = [detector.observe(t, graph(46), graph(15+t%8, wave=True), 2.5, native_corroborated=True) for t in range(0, 42, 2)]
        self.assertEqual([i*2 for i,r in enumerate(results) if r['alert']], [30])
        self.assertEqual(results[-1]['detector_kind'], 'flat_curve')

    def test_floor_flat_curve_with_visible_system_cpu_alerts(self):
        detector = FlatlineDetector()
        # 8% CPU > 6.52% visible threshold
        results = [detector.observe(t, graph(46), graph(15+t%8, wave=True), 8.0) for t in range(0, 42, 2)]
        self.assertEqual([i*2 for i,r in enumerate(results) if r['alert']], [30])
        self.assertEqual(results[-1]['detector_kind'], 'flat_curve')

    def test_empty_aggregate_with_static_cores_does_not_trigger(self):
        self.assertFalse(any(r['alert'] for r in self.empty_sequence(moving=False)))

    def test_unpainted_or_partial_frames_rejected_even_with_cpu_activity(self):
        for background in (0,32,255):
            image = np.full((50,75,3),background,np.uint8)
            self.assertFalse(empty_chart(image))
            r=FlatlineDetector().observe(0,image,graph(),8)
            self.assertEqual(r['state'],'invalid')
        image=empty_graph();image[:,0,:]=255
        self.assertFalse(empty_chart(image))

    def test_empty_confirmation_restarts_after_missing_activity_or_capture_gap(self):
        for disruption in ('activity','gap'):
            detector=FlatlineDetector()
            for t in range(0,28,2):
                detector.observe(t,empty_graph(),graph(15+t%8,wave=True),8)
            if disruption=='activity':
                detector.observe(28,empty_graph(),graph(wave=True),None)
                now=30
            else:
                now=40
            result=detector.observe(now,empty_graph(),graph(wave=True),8)
            self.assertEqual(result['seconds'],0)
            self.assertFalse(result['alert'])

    def test_curve_to_empty_requires_new_confirmation(self):
        detector=FlatlineDetector()
        self.sequence(detector,lambda t:graph(),end=28)
        result=detector.observe(28,empty_graph(),graph(wave=True),8)
        self.assertEqual(result['seconds'],0)
        self.assertFalse(result['alert'])

if __name__=='__main__':unittest.main()
