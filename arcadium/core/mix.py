"""Who is heard when several things sound at once.

Every effect has a *role*. The role, not the game, decides how loud it is, how many of its kind may sound together, and
who gives way:

- ``alarm``: something went badly wrong. One at a time; the music and everything else step back.
- ``reward``: something went well. One at a time; the music steps back.
- ``action``: what the player just did (anything not listed here). Two at a time.
- ``routine``: heard all the time: steps, slides, ticks. One at a time, quiet, never faster than ``PACE``.
- ``menu``: the menus and panels. One at a time.
- ``place``: now and then, from far away. One at a time, and gone when something matters.
- ``note``: a tune the player plays. A few ring together, and nothing cuts them short but a new one.

Sounds that start within ``MOMENT`` of each other are one event, so only the most important of them is heard. A sound
never plays over its own last copy, and no more than ``MOST`` are heard at once.
"""

from __future__ import annotations

from typing import NamedTuple

MOMENT = 0.05
MOST = 3
PACE = 0.075


class Role(NamedTuple):
    rank: int            # the higher one is kept
    most: int            # how many at once
    loud: float          # how loud a recording may be, in dBFS (``dsp.loudness``): louder ones are turned down to it
    duck: float = 0.0    # how far the music and the loops step back


ROLES = {
    "alarm": Role(5, 1, -19.0, 0.5),
    "reward": Role(4, 1, -22.0, 0.35),
    "note": Role(3, 4, -22.0),
    "menu": Role(3, 1, -26.0),
    "action": Role(2, 2, -24.0),
    "routine": Role(1, 1, -31.0),
    "place": Role(0, 1, -31.0),
}

_NAMES = {
    "alarm": """explode boom hurt lose lm_out lm_dark lm_through nh_crash ne_bomb pr_die kr_fail jl_crumble sa_alarm sh_slam
        sh_shade_out sh_snuff sh_full sh_roar sk_end bf_over mt_fall mt_over tb_fall tb_crack wr_lost ad_wail_big""",
    "reward": """win powerup coin score bell clear confirm lm_cluster lm_crystal lm_light lm_arrive hd_sector hd_warp mt_home
        mt_gem mt_star mt_all mt_cup pr_cp pr_perfect rb_flag rb_gate rb_ring sh_orb sh_dissolve sh_kindle sh_gather sk_true
        sk_ten sk_height sk_best bf_clear bf_quad bf_level bf_win sk_top sk_grow wr_solved wr_life wr_star gq_chime gc_make""",
    "routine": """tick step hover flap engine heartbeat ad_beat1 ad_beat2 ad_thrust dr_step lm_grit lm_hum lm_pebble lm_step_brick
        lm_step_earth lm_step_rock lm_step_stone lm_step_water lm_step_wet lm_rustle lm_swish lm_shimmer lm_low mt_tick mt_rail mt_gate
        mt_rim mt_litter ne_shot ne_hit ne_spawn ne_hum nh_tick nh_rumble pr_land pt_deal sa_shot sa_hit sh_step_grass sh_step_rug
        sh_step_slate sh_step_stone sh_rung sh_warn tb_tick td_pulse td_arc td_field tf_slide tf_spawn tf_bump wr_pat wr_clink wr_lift
        wr_heart sk_go kr_tick ui_move bf_move bf_no""",
    "menu": "ui_choose ui_open ui_close ui_switch ui_no",
    "place": """lm_owl lm_wings lm_plink lm_chain lm_groan lm_slab lm_scurry lm_paper lm_toll lm_frog lm_gurgle lm_sigh lm_ring lm_gleam
        lm_burn lm_gutter mt_owl mt_chime mt_creak mt_swish mt_clouds mt_breaker mt_buoy mt_crow mt_cuckoo mt_frogs mt_geese mt_gull
        mt_hum mt_ice mt_lights mt_sheep mt_stream mt_swift sh_owl sh_drip sh_creak sh_flap sh_wail sh_bell sh_toll sh_paper
        sk_beep sk_clock sk_cooling sk_copter sk_gust sk_horn sk_jet sk_liner sk_pigeons sk_radio sk_siren sk_steel sk_swifts
        sk_crash sk_thunder sk_tram sk_lights  wr_chime wr_creak wr_cuckoo wr_fizz wr_gull wr_hoopoe wr_horn wr_pecker wr_purr
        wr_radio wr_trumpet""",
}
ROLE_OF = {name: role for role, names in _NAMES.items() for name in names.split()}


# what plays where there are no recordings (the web version)
STAND_IN = {"ui_move": "tick", "ui_choose": "click", "ui_open": "open", "ui_close": "back", "ui_switch": "toggle", "ui_no": "error",
            "bf_move": "tick", "bf_no": "tick", "bf_turn": "rotate", "bf_hold": "swap", "bf_land": "land", "bf_drop": "drop",
            "bf_clear": "clear", "bf_quad": "powerup", "bf_level": "match", "bf_win": "win", "bf_over": "lose", "bf_count": "blip"}


def role_of(name: str) -> str:
    return "note" if name.startswith("note:") else ROLE_OF.get(name, "action")


def gain(role: str, loud: float, volume: float) -> float:
    """What to play a recording of loudness ``loud`` at. The game's ``volume`` still tells a soft touch from a hard one, but
    with less between them; only something far away fades all the way."""
    volume = max(0.0, min(1.0, volume))
    k = volume if role in ("place", "note") else volume ** 0.6
    return k * min(1.0, 10 ** ((ROLES[role].loud - loud) / 20))


class Voice(NamedTuple):
    name: str
    role: str
    start: float
    end: float
    channel: object
    sound: object


def admit(voices: list[Voice], name: str, role: str, now: float) -> tuple[bool, list[Voice]]:
    """Whether a new sound may be heard beside ``voices``, and which of them make way for it."""
    me = ROLES[role]
    if role == "note":
        notes = [v for v in voices if v.role == "note"]
        return True, notes[: max(0, len(notes) - me.most + 1)]
    rest = [v for v in voices if v.role != "note"]
    if role == "routine" and any(v.role == role and now - v.start < PACE for v in rest):
        return False, []
    gone = [v for v in rest if v.name == name]
    rest = [v for v in rest if v.name != name]
    moment = [v for v in rest if now - v.start < MOMENT]
    if any(ROLES[v.role].rank > me.rank for v in moment):
        return False, []
    gone += [v for v in moment if ROLES[v.role].rank < me.rank]
    if role == "place" and any(ROLES[v.role].duck for v in rest):
        return False, []
    if me.duck:
        gone += [v for v in rest if v.role == "place" and v not in gone]
    same = [v for v in rest if v.role == role and v not in gone]
    gone += same[: max(0, len(same) - me.most + 1)]
    left = sorted((v for v in rest if v not in gone), key=lambda v: (ROLES[v.role].rank, v.start))
    over = len(left) - MOST + 1
    if over > 0:
        if ROLES[left[0].role].rank > me.rank:
            return False, []
        gone += left[:over]
    return True, gone

