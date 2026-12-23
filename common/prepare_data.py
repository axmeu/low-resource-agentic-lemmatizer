import argparse
import random

from common.data import prepare, read_conllu


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--language", required=True)
    parser.add_argument("--description", default="")
    parser.add_argument("--train", nargs="+")
    parser.add_argument("--dev", nargs="+")
    parser.add_argument("--test", nargs="+")
    parser.add_argument("--all", nargs="+")
    parser.add_argument("--keep-upos", nargs="*", default=None)
    parser.add_argument("--skip-upos", nargs="*", default=["PUNCT", "SYM", "NUM"])
    parser.add_argument("--test-share", type=float, default=0.4)
    parser.add_argument("--dev-share", type=float, default=0.15)
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args()

    def load(paths):
        out = []
        for path in paths:
            out += read_conllu(path, args.keep_upos, args.skip_upos)
        return out

    if args.all:
        sentences = load(args.all)
        random.Random(args.seed).shuffle(sentences)
        n_test = int(len(sentences) * args.test_share)
        n_dev = int(len(sentences) * args.dev_share)
        test, dev, pool = sentences[:n_test], sentences[n_test : n_test + n_dev], sentences[n_test + n_dev :]
    elif args.train and args.dev and args.test:
        pool, dev, test = load(args.train), load(args.dev), load(args.test)
    else:
        parser.error("give --all, or --train --dev --test")

    description = args.description or f"word forms of {args.language}"
    prepare(args.language, description, pool, dev, test)
    print(f"{args.language}: pool {len(pool)} sentences, dev {len(dev)}, hidden test {len(test)}")
    print(f"test tokens: {sum(len(s['tokens']) for s in test)}")


if __name__ == "__main__":
    main()
