"""Who is heard when several things sound at once.

Every effect has a *role*. The role, not the game, decides how loud it is, how many of its kind may sound together, and
who gives way:

- ``alarm``: something went badly wrong. One at a time; the music and everything else step back.
- ``reward``: something went well. One at a time; the music steps back.
- ``action``: what the player just did (anything not listed here). Two at a time.
- ``routine``: heard all the time: steps, slides, ticks. One at a time, quiet, never faster than ``PACE``.
- ``place``: now and then, from far away. One at a time, and gone when something matters.
- ``note``: what the player plays: a tune, a wing beat, a match of stones. A few ring together, and nothing silences them but a new one.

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
    "action": Role(2, 2, -24.0),
    "routine": Role(1, 1, -31.0),
    "place": Role(0, 1, -31.0),
}

_NAMES = {
    "alarm": """explode boom hurt lose lm_out lm_dark lm_through nh_crash ne_bomb ne_lost ne_off ne_burst pr_die kr_fail jl_crumble sa_alarm sh_slam
        hx_end sh_shade_out sh_snuff sh_full sh_roar sk_end mt_fall mt_over tb_fall tb_crack tb_splash tb_ice wr_lost ad_lost mo_hit gc_end pd_lost bf_lost bf_out
        fu_lost ed_blast ed_out ed_dead ed_v_boss1 ed_v_boss2 ed_v_mimic sp_wall sp_pot sp_body""",
    "reward": """win powerup coin score bell clear hx_land hx_best lm_cluster lm_crystal lm_light lm_arrive hd_sector hd_warp mt_home
        mt_gem mt_star mt_all mt_cup pr_cp pr_perfect rb_flag rb_gate rb_ring sh_orb sh_dissolve sh_kindle sh_gather sk_true
        sk_ten sk_height sk_best tb_home tb_rising ne_sign ne_letter ne_step ne_gift ne_back sk_top sk_grow wr_solved wr_life wr_star gq_chime
        ne_best ed_warden_down ed_eater_down ed_won ed_best ed_chest ed_heal ed_clarity
        ad_clear ad_flawless ad_gift ad_best ad_step ad_back mo_best gc_level gc_best
        pd_point pd_last pd_best pd_won bf_row4 bf_hour bf_empty bf_time bf_won bf_level fu_won fu_best sp_gold sp_best""",
    "routine": """tick step hover flap engine heartbeat hx_beat_lacquer hx_beat_clockwork hx_beat_ice hx_beat_foundry
        hx_beat_above hx_off_lacquer hx_off_clockwork hx_off_ice hx_off_foundry hx_off_above ad_beat1 ad_beat2 ad_fire ad_wait dr_step lm_grit lm_hum lm_pebble lm_step_brick
        lm_step_earth lm_step_rock lm_step_stone lm_step_water lm_step_wet lm_rustle lm_swish lm_shimmer lm_low mt_tick mt_rail
        mt_rim mt_litter ne_shot ne_tink ne_clink ne_rail ne_bulb ne_strike ne_catch ne_link nh_tick nh_rumble pr_land pt_deal sa_shot sa_hit sh_step_grass sh_step_rug
        sh_step_slate sh_step_stone sh_rung sh_warn tb_tick tb_crumbs tb_bump wr_pat wr_clink wr_lift
        wr_heart sk_go kr_tick
        ed_step_stone ed_step_clay ed_step_water ed_step_rock ed_leather ed_mail ed_plate ed_patter ed_slap ed_stave ed_tread ed_robe
        ed_creak ed_bump gc_lift pd_count pd_ratchet pd_wall bf_slide bf_stuck bf_sink bf_touch bf_tick fu_let
        sp_turn_palm sp_turn_lily sp_turn_night sp_fall_palm sp_fall_lily sp_fall_night""",
    "note": "tb_ring ne_gem ad_heart mo_flap mo_spark mo_spark_night gc_match gc_jet gc_bomb gc_prism gc_made pd_ring bf_note bf_combo bf_row1 bf_row2 bf_row3 fu_land fu_wood fu_ring fu_bead",
    "place": """lm_owl lm_wings lm_plink lm_chain lm_groan lm_slab lm_scurry lm_paper lm_toll lm_frog lm_gurgle lm_sigh lm_ring lm_gleam
        lm_burn lm_gutter mt_owl mt_chime mt_creak mt_swish mt_clouds mt_breaker mt_buoy mt_crow mt_cuckoo mt_frogs mt_geese mt_gull
        mt_hum mt_ice mt_lights mt_sheep mt_stream mt_swift sh_owl sh_drip sh_creak sh_flap sh_wail sh_rumble sh_paper
        sk_beep sk_clock sk_cooling sk_copter sk_gust sk_horn sk_jet sk_liner sk_pigeons sk_radio sk_siren sk_steel sk_swifts
        sk_crash sk_thunder sk_tram sk_lights tb_fish tb_swallow tb_dragonfly tb_frog tb_bell tb_sing tb_groan tb_gust tb_drop tb_hum tb_shoal
        ne_drip ne_buzz ne_train ne_steam ne_can ne_cat ne_ball ne_coin ne_cards wr_chime wr_creak wr_cuckoo wr_fizz wr_gull wr_hoopoe wr_horn wr_pecker wr_purr
        wr_radio wr_trumpet
        ed_drip ed_slab ed_sigh ed_chain ed_door ed_moan ed_gulp ed_frog ed_crack ed_groan ed_hiss ed_scurry ed_wings ed_fish
        ed_flare ed_snore
        ad_grains ad_train ad_whistler ad_crack ad_geyser ad_comet ad_erupt ad_bolt ad_slag ad_song ad_storm ad_spores ad_beep
        ad_rocket ad_voice mo_hour
        pd_bell pd_chips pd_baton pd_sigh pd_meow pd_mrr pd_purr pd_bird pd_bee pd_sprinkler pd_log pd_mouse pd_chime pd_airship pd_piano pd_train pd_gull pd_buoy pd_steamer
        bf_robin bf_globe bf_page bf_orange bf_gull bf_boat bf_train bf_pigeon bf_steam bf_sled bf_icicle bf_groan bf_orrery bf_comet bf_scope bf_shutter bf_hawk bf_dune
        fu_bird fu_pop fu_owl fu_creak fu_tool fu_cloth
        sp_bird sp_drop sp_iron sp_leaf sp_gecko sp_fish sp_frog sp_plink sp_wings sp_cricket sp_owl sp_moth""",
}
ROLE_OF = {name: role for role, names in _NAMES.items() for name in names.split()}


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

