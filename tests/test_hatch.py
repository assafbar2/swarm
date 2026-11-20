from swarm.census import load_census
from swarm.constraints import reject_reason
from swarm.hatch import hatch, hatch_more
from swarm.slices import COVERING, CALLOUTS


def test_rejects_impossible_people():
    people = hatch(load_census(), seed=0, n=200)
    for person in people:
        assert reject_reason(person) is None
    assert len(people) == 200


def test_india_corporate_is_a_crowd():
    people = hatch(load_census(), seed=1, n=2000)
    india = sum(1 for p in people if p["human"]["geo"] == "india")
    us = sum(1 for p in people if p["human"]["geo"] == "us")
    india_corp = sum(
        1
        for p in people
        if p["human"]["geo"] == "india" and p["human"]["shop"] == "corporate"
    )
    assert india > 300, india
    assert us > india * 0.8, (us, india)
    assert india_corp > 200, india_corp


def test_trying_is_not_enterprise():
    people = hatch(load_census(), seed=2, n=300)
    bad = [
        p
        for p in people
        if p["life"]["stage"] == "trying" and p["account"]["plan"] == "enterprise"
    ]
    assert bad == []


def test_covering_map_is_everyone():
    people = hatch(load_census(), seed=1, n=400)
    covered = [p for p in people if any(pred(p) for _, _, pred in COVERING)]
    assert len(covered) == 400


def test_us_founder_23_exists():
    people = hatch(load_census(), seed=1, n=2000)
    pred = next(fn for sid, _, fn in CALLOUTS if sid == "us_founder_23")
    n = sum(1 for p in people if pred(p))
    assert 20 <= n <= 250, n


def test_waterfall_emea_self_hosts_more_than_us():
    people = hatch(load_census(), seed=3, n=600)
    eu = [p for p in people if p["human"]["geo"] == "europe"]
    us = [p for p in people if p["human"]["geo"] == "us"]
    assert eu and us
    eu_sh = sum(1 for p in eu if p["account"]["deployment"] == "self_hosted") / len(eu)
    us_sh = sum(1 for p in us if p["account"]["deployment"] == "self_hosted") / len(us)
    assert eu_sh > us_sh, (eu_sh, us_sh)


def test_waterfall_americas_are_founders():
    people = hatch(load_census(), seed=3, n=600)
    am = [p for p in people if p["human"]["geo"] in ("us", "latam")]
    founders = sum(1 for p in am if p["human"]["seat"] == "founder")
    assert founders / len(am) > 0.48, founders / len(am)


def test_waterfall_apac_are_mostly_ics():
    people = hatch(load_census(), seed=3, n=600)
    apac = [p for p in people if p["human"]["geo"] in ("india", "east_asia")]
    assert apac
    ics = sum(1 for p in apac if p["human"]["seat"] == "coder")
    assert ics / len(apac) > 0.80, ics / len(apac)


def test_hatch_more_can_force_a_slice():
    extra = hatch_more(12, seed=9, force={"human.geo": "india", "human.shop": "corporate"})
    assert len(extra) == 12
    assert all(p["human"]["geo"] == "india" and p["human"]["shop"] == "corporate" for p in extra)
    assert all(reject_reason(p) is None for p in extra)


def test_hatch_seed_1_is_deterministic():
    a = hatch(load_census(), seed=1, n=80)
    b = hatch(load_census(), seed=1, n=80)
    assert [p["display_name"] for p in a] == [p["display_name"] for p in b]
    assert [p["human"]["geo"] for p in a] == [p["human"]["geo"] for p in b]


def test_hatch_seed_1_mix_matches_golden():
    from swarm.mix import mix_report

    people = hatch(load_census(), seed=1, n=80)
    report = mix_report(people)
    snippet = (
        "n = 80\n"
        "\n"
        "stage\n"
        "  in                        55   68.8%\n"
        "  trying                    13   16.2%\n"
        "  pissed                     7    8.8%\n"
        "  gone                       5    6.2%\n"
        "\n"
        "geo\n"
        "  us                        24   30.0%\n"
        "  europe                    19   23.8%\n"
    )
    assert report.startswith(snippet)
    assert "india × corporate" in report

