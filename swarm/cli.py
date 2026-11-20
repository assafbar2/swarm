from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

from swarm.census import DEFAULT_CENSUS, load_census
from swarm.db import DEFAULT_DB, load_people, save_people
from swarm.floor import write_floor
from swarm.hatch import hatch
from swarm.mix import mix_report
from swarm.physics import MOVES, feel, pick_camp
from swarm.slices import slices_report


def cmd_form(args: argparse.Namespace) -> None:
    from swarm.pack import set_pack

    if getattr(args, "pack", None):
        set_pack(args.pack)
    census = load_census(Path(args.census) if args.census else None)
    people = hatch(census, seed=args.seed, n=args.n)
    db = save_people(people, seed=args.seed, path=Path(args.db) if args.db else None)
    html = write_floor(people)
    print(mix_report(people))
    print(f"sqlite: {db}")
    print(f"floor:  {html}")
    try:
        from swarm.engine import run_copy

        snap = run_copy("hatch")
        print(f"copy:   {snap['copy_id']}")
    except Exception:
        pass
    print("open the html file in a browser. color = geo. hover a dot.")


def cmd_mix(_: argparse.Namespace) -> None:
    print(mix_report(load_people()))


def cmd_floor(_: argparse.Namespace) -> None:
    path = write_floor(load_people())
    print(path)


def cmd_show(args: argparse.Namespace) -> None:
    people = load_people()
    if args.geo or args.shop:
        people = [
            p
            for p in people
            if (not args.geo or p["human"]["geo"] == args.geo)
            and (not args.shop or p["human"]["shop"] == args.shop)
        ]
    for p in people[: args.n]:
        h = p["human"]
        print(f"{p['display_name']:22} {h['age']} {h['seat']:8} {h['geo']:10} {h['shop']:10} {h['frameworks'][0]:8} {p['life']['stage']}")
        print(f"  {p['origin']}")
        print()


def cmd_slices(_: argparse.Namespace) -> None:
    print(slices_report(load_people()))


def cmd_walk(args: argparse.Namespace) -> None:
    people = load_people()
    spec = MOVES[args.target]
    camps = Counter(pick_camp(feel(p, spec)) for p in people)
    n = len(people)
    print(f"move: {spec['kind']} {args.target}  ({spec['title']})")
    for k, v in camps.most_common():
        print(f"  {k:18} {v:5}  {100.0 * v / n:5.1f}%")


def cmd_jump(args: argparse.Namespace) -> None:
    from swarm.engine import run_jump

    out = run_jump(days=args.days)
    print(f"jumped {out['days']} days → day {out['day']}")
    print("transitions", out.get("transitions"))
    print("stages", out.get("stages"))


def cmd_copy(args: argparse.Namespace) -> None:
    from swarm.engine import run_copy

    out = run_copy(args.id)
    print(out["copy_id"])


def cmd_restore(args: argparse.Namespace) -> None:
    from swarm.engine import run_restore

    out = run_restore(args.id)
    print(f"restored {out['copy_id']} · day {out['day']} · n={out['mix']['n']}")


def cmd_talk(args: argparse.Namespace) -> None:
    from swarm.engine import run_talk

    out = run_talk(args.person_id, args.message)
    print(out["name"])
    print(out["reply"])


def cmd_serve(args: argparse.Namespace) -> None:
    import uvicorn

    from swarm.pack import set_pack

    set_pack(args.pack)
    print(f"floor → http://{args.host}:{args.port}/")
    uvicorn.run(
        "swarm.api:app",
        host=args.host,
        port=args.port,
        reload=True,
        reload_dirs=["swarm", "packs", "schema"],
    )


def main() -> None:
    p = argparse.ArgumentParser(prog="swarm")
    sub = p.add_subparsers(dest="cmd", required=True)

    def _form_args(parser):
        parser.add_argument("--seed", type=int, default=1)
        parser.add_argument("--n", type=int, default=None)
        parser.add_argument("--pack", default="demo")
        parser.add_argument("--census", default=str(DEFAULT_CENSUS))
        parser.add_argument("--db", default=str(DEFAULT_DB))
        parser.set_defaults(func=cmd_form)

    _form_args(sub.add_parser("form", help="mint the swarm"))
    _form_args(sub.add_parser("hatch", help="same as form"))

    sub.add_parser("mix", help="print the live mix").set_defaults(func=cmd_mix)
    sub.add_parser("slices", help="covering map + audience callouts").set_defaults(func=cmd_slices)
    sub.add_parser("floor", help="rewrite data/floor.html").set_defaults(func=cmd_floor)
    w = sub.add_parser("walk", help="score a move (does not save)")
    w.add_argument("--target", default="ai.autofix")
    w.set_defaults(func=cmd_walk)

    j = sub.add_parser("jump", help="jump time (a month later)")
    j.add_argument("--days", type=int, default=30)
    j.set_defaults(func=cmd_jump)

    c = sub.add_parser("copy", help="snapshot the sqlite")
    c.add_argument("--id", dest="id", default=None)
    c.set_defaults(func=cmd_copy)

    r = sub.add_parser("restore", help="restore a snapshot")
    r.add_argument("id")
    r.set_defaults(func=cmd_restore)

    t = sub.add_parser("talk", help="talk to one builder")
    t.add_argument("person_id")
    t.add_argument("message")
    t.set_defaults(func=cmd_talk)

    srv = sub.add_parser("serve", help="live floor + API")
    srv.add_argument("--host", default="127.0.0.1")
    srv.add_argument("--port", type=int, default=8765)
    srv.add_argument("--pack", default="demo")
    srv.set_defaults(func=cmd_serve)

    s = sub.add_parser("show", help="print a few builders")
    s.add_argument("-n", type=int, default=5)
    s.add_argument("--geo")
    s.add_argument("--shop")
    s.set_defaults(func=cmd_show)

    args = p.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
