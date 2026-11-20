"""
Sentinel: a UAV formation under GNSS spoofing and jamming, watched by LLM supervisors.
"""

import argparse

from swarm_squad import config

DEFAULT_MODEL = "llama3.2:3b-instruct-q4_K_M"


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="swarm-squad run sentinel", description=__doc__
    )
    sub = parser.add_subparsers(dest="command")

    gen = sub.add_parser("generate", help="Simulate a dataset of episodes")
    gen.add_argument("--name", default="train")
    gen.add_argument("--episodes", type=int, default=300)
    gen.add_argument("--seed", type=int, default=0)
    gen.add_argument("--vehicles", type=int, default=10)
    gen.add_argument("--spoof-rate", type=float, nargs=2, default=(0.05, 0.5))
    gen.add_argument("--spoof-prob", type=float, default=0.5)
    gen.add_argument("--jam-prob", type=float, default=0.5)

    sup = sub.add_parser("supervise", help="Run the LLM supervisors over a dataset")
    sup.add_argument("--name", default="train")
    sup.add_argument("--model", default=DEFAULT_MODEL)
    sup.add_argument("--embed-model", default="nomic-embed-text")
    sup.add_argument("--url", default=config.OLLAMA_API_URL)
    sup.add_argument("--workers", type=int, default=4)
    sup.add_argument("--episodes", type=int, help="Only the first N episodes")

    args = parser.parse_args(argv)
    from swarm_squad.scripts.sentinel import dataset

    if args.command == "generate":
        dataset.generate(
            args.name,
            args.episodes,
            args.seed,
            n_vehicles=args.vehicles,
            spoof_rate=tuple(args.spoof_rate),
            spoof_prob=args.spoof_prob,
            jam_prob=args.jam_prob,
        )
        print(f"Wrote {args.episodes} episodes to {dataset.root(args.name)}")
    elif args.command == "supervise":
        from swarm_squad.scripts.sentinel.supervisor import Ollama

        llm = Ollama(args.url, args.model, args.embed_model)
        dataset.supervise_all(args.name, llm, args.workers, args.episodes)
    else:
        parser.print_help()
    return 0
