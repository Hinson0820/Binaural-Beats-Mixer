"""Offline tests for the optional preset exporter."""

import unittest
from importlib.util import find_spec

if find_spec("sstim") is None:
    raise unittest.SkipTest("The optional exporter requires sstim")

from binaural_beats_mixer import SegmentConfig
from export_sstim import describe


BASE = "https://example.org/stimuli/test/"


class ExportTest(unittest.TestCase):
    def test_binaural_carriers_share_one_difference_signal(self):
        segment = SegmentConfig.resolve("alpha", {"carrier_freq": 200, "duration": 12})
        graph = describe(segment, BASE).graph()
        term = graph.namespace_manager.expand_curie
        signals = set()
        for ear, hz in [("Left", 195), ("Right", 205)]:
            channel = graph.value(
                predicate=term("sstim-ex:hasBodyPlacement"),
                object=term(f"sstim-ex:placementEar{ear}"),
            )
            self.assertIsNotNone(channel)
            duration = graph.value(channel, term("sstim:channelDurationSeconds"))
            self.assertEqual(duration.toPython(), 12)
            rendering = graph.value(channel, term("sstim:hasSignalRendering"))
            carrier = graph.value(rendering, term("sstim:renderingCarrierHz"))
            self.assertEqual(carrier.toPython(), hz)
            signals.add(graph.value(rendering, term("sstim:rendersSignal")))
        self.assertEqual(len(signals), 1)
        rate = graph.value(signals.pop(), term("sstim:hzMin"))
        self.assertEqual(rate.toPython(), 10)

    def test_iso_uses_amplitude_modulation(self):
        segment = SegmentConfig.resolve("theta", {"low_mode": "iso"})
        graph = describe(segment, BASE).graph()
        term = graph.namespace_manager.expand_curie
        mechanisms = list(graph.objects(None, term("sstim:hasRenderingMechanism")))
        self.assertEqual(mechanisms, [term("sstim-v:mechanismAmplitudeModulation")])

    def test_reject_lossy_or_degenerate_inputs(self):
        for segment in [
            SegmentConfig.resolve("theta-gamma"),
            SegmentConfig(low_mode="iso", low_pulse_shape="drum"),
            SegmentConfig(low_mode="iso", iso_depth=0),
            SegmentConfig(carrier_freq=5, beat_freq=10),
            SegmentConfig(pink_noise_volume=0.1),
        ]:
            with self.assertRaises(ValueError):
                describe(segment, BASE)
