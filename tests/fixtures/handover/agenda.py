"""Display the handover list without changing its source."""
import argparse
import csv


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv_file")
    parser.add_argument("--owner", help="show one person's items")
    args = parser.parse_args()
    with open(args.csv_file, encoding="utf-8-sig", newline="") as source:
        for item in csv.DictReader(source):
            if args.owner is not None and item["owner"] != args.owner:
                continue
            print("{id} | {owner} | {status} | {title}".format_map(item))


if __name__ == "__main__":
    main()
