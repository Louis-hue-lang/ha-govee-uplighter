"""Trames comparées octet par octet aux relevés de govee-lan-bridge, et règles du H60B0."""
import importlib.util
import pathlib

_path = pathlib.Path(__file__).parents[1] / "custom_components" / "govee_uplighter" / "protocol.py"
_spec = importlib.util.spec_from_file_location("protocol", _path)
P = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(P)


def hexf(b):
    return b.hex(" ")


def test_frames_match_captures():
    cases = {
        "33 30 03 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00": P.f_section(3, False),
        "33 30 01 01 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 03": P.f_section(1, True),
        "33 05 2c 03 01 0a 8c 00 00 00 00 00 00 00 00 00 00 00 00 9e": P.f_kelvin(3, 2700),
        "33 05 2c 03 01 19 64 00 00 00 00 00 00 00 00 00 00 00 00 65": P.f_kelvin(3, 6500),
        "33 05 2c 03 02 01 00 00 00 00 00 00 00 00 00 00 00 00 00 1a": P.f_brightness(3, 1),
        "33 05 2c 01 02 64 00 00 00 00 00 00 00 00 00 00 00 00 00 7d": P.f_brightness(1, 100),
        "33 05 2c 01 03 37 00 00 00 00 00 00 00 00 00 00 00 00 00 2f": P.f_flow(55),
        "33 05 2c 01 01 00 ff ff 00 00 00 00 00 00 00 00 00 00 00 1a": P.f_rgb(1, 0, 255, 255),
    }
    for want, got in cases.items():
        assert hexf(got) == want


def test_lower_never_gets_colour():
    u = P.Uplighter()
    frames = u.apply({"lower": {"on": True, "rgb": (255, 0, 0), "kelvin": None}})
    assert all(not hexf(f).startswith("33 05 2c 03 01") or f[7:10] == b"\0\0\0" for f in frames)


def test_two_section_limit_turns_off_longest_on():
    u = P.Uplighter()
    u.apply({"ripple": {"on": True}})
    u.apply({"side": {"on": True}})
    frames = [hexf(f) for f in u.apply({"lower": {"on": True}})]
    assert frames[0].startswith("33 30 01 00")  # ripple, allumée la première, s'éteint
    assert not u.state["ripple"]["on"] and u.state["side"]["on"] and u.state["lower"]["on"]


def test_per_zone_white_is_independent():
    u = P.Uplighter()
    frames = [hexf(f) for f in u.apply({"ripple": {"on": True, "kelvin": 2700}, "lower": {"on": True, "kelvin": 6500}})]
    assert any(f.startswith("33 05 2c 01 01") and "0a 8c" in f for f in frames)
    assert any(f.startswith("33 05 2c 03 01 19 64") for f in frames)


def test_side_segments_masks():
    u = P.Uplighter()
    u.apply({"side": {"on": True}})
    frames = [hexf(f) for f in u.apply({"segments": {0: {"rgb": (0, 255, 0)}, 3: {"rgb": (0, 255, 0)}}})]
    assert any(f.startswith("33 05 2c 02 01 00 ff 00 00 00 09") for f in frames)  # masque 0b1001


def test_lamp_off_is_power_only():
    u = P.Uplighter()
    assert [hexf(f) for f in u.apply({"lamp": {"on": False}})] == [hexf(P.f_power(False))]


def test_flow_clamped():
    u = P.Uplighter()
    assert hexf(u.apply({"flow": 250})[0]).startswith("33 05 2c 01 03 64")


# -- H6076 ---------------------------------------------------------------------------------------

def test_h6076_segment_frames_match_live_test():
    # Trames envoyées le 2026-12-02 et vérifiées en photo sur la lampe de Louis
    assert hexf(P.f_seg_rgb(255, 0, 0, 0x07)).startswith("33 05 15 01 ff 00 00 00 00 00 00 00 07 00")
    assert hexf(P.f_seg_brightness(10, 0x01)).startswith("33 05 15 02 0a 01 00")
    assert hexf(P.f_gradient(True)).startswith("33 14 01")


def test_h6076_segments_grouped_by_colour():
    lamp = P.SegmentLamp()
    cmds, frames = lamp.apply_all({"segments": {0: {"rgb": (255, 0, 0)}, 1: {"rgb": (255, 0, 0)}, 6: {"rgb": (0, 0, 255)}}})
    f = [hexf(x) for x in frames]
    assert any(x.startswith("33 05 15 01 ff 00 00 00 00 00 00 00 03 00") for x in f)
    assert any(x.startswith("33 05 15 01 00 00 ff 00 00 00 00 00 40 00") for x in f)
    assert lamp.power["mode"] == "segments"


def test_h6076_whole_lamp_uses_documented_commands():
    lamp = P.SegmentLamp()
    cmds, frames = lamp.apply_all({"lamp": {"on": True, "kelvin": 2000, "brightness": 128}})
    assert ("colorwc", {"color": {"r": 0, "g": 0, "b": 0}, "colorTemInKelvin": 2200}) in cmds  # borné à 2200 K
    assert ("brightness", {"value": 50}) in cmds and frames == []
    assert lamp.apply_all({"lamp": {"on": False}}) == ([("turn", {"value": 0})], [])


def test_h6076_segment_off_is_black():
    lamp = P.SegmentLamp()
    _, frames = lamp.apply_all({"segments": {3: {"on": False}}})
    assert hexf(frames[0]).startswith("33 05 15 01 00 00 00 00 00 00 00 00 08 00")


# -- Synchro ---------------------------------------------------------------------------------------

def test_mirror_ripple_tint_to_column():
    assert P.mirror("sections", "segments", "ripple", {"on": True, "kelvin": 2700}) == [("lamp", {"kelvin": 2700, "on": True})]
    assert P.mirror("sections", "segments", "ripple", {"on": False}) == []
    assert P.mirror("sections", "segments", "side", {"on": True, "rgb": (255, 0, 0)}) == []


def test_mirror_column_to_uplighter_ripple():
    out = P.mirror("segments", "sections", "lamp", {"on": True, "brightness": 128, "rgb": (0, 0, 255)})
    assert out == [("lamp", {"on": True, "brightness": 128}), ("ripple", {"rgb": (0, 0, 255), "on": True})]
    assert P.mirror("segments", "sections", "segments", {0: {"rgb": (1, 2, 3)}}) == []
    assert P.mirror("segments", "sections", "gradient", True) == []


def test_mirror_power_off_both_ways():
    assert P.mirror("segments", "sections", "lamp", {"on": False}) == [("lamp", {"on": False})]
    assert P.mirror("sections", "segments", "lamp", {"on": False}) == [("lamp", {"on": False})]


def test_mirrored_column_kelvin_is_clamped_on_uplighter():
    u = P.Uplighter()
    for key, cmd in P.mirror("segments", "sections", "lamp", {"on": True, "kelvin": 2200}):
        frames = u.apply({key: cmd})
    assert u.state["ripple"]["kelvin"] == 2700


def test_snapshot_uplighter_gives_power_brightness_and_ripple_tint():
    u = P.Uplighter()
    u.apply({"lamp": {"on": True, "brightness": 128}, "ripple": {"on": True, "kelvin": 3000}})
    assert u.snapshot() == [("lamp", {"on": True, "brightness": 128}), ("ripple", {"on": True, "kelvin": 3000})]
    u.apply({"lamp": {"on": False}})
    assert u.snapshot() == [("lamp", {"on": False})]


def test_snapshot_column_in_segments_mode_uses_middle_segment():
    lamp = P.SegmentLamp()
    lamp.apply_all({"segments": {3: {"rgb": (0, 255, 0)}}})
    assert lamp.snapshot() == [("lamp", {"on": True, "brightness": 255, "rgb": (0, 255, 0)})]


# -- devStatus ------------------------------------------------------------------------------------

def test_status_updates_power_and_brightness():
    u = P.Uplighter()
    assert u.apply_status({"onOff": 0, "brightness": 100}) is True
    assert u.power["on"] is False
    assert u.apply_status({"onOff": 0, "brightness": 100}) is False  # rien de nouveau
    lamp = P.SegmentLamp()
    assert lamp.apply_status({"onOff": 1, "brightness": 50}) is True
    assert P.pct(lamp.power["brightness"]) == 50
