#!/usr/bin/python3
import yaml
import os
import sys
import boto3
import socket
import argparse
from pathlib import Path
import logging

HOST_NAME = socket.gethostname()
CONFIG_FILE = "./config.yaml"
DUMP_EXT = ".pgdump"


def parse_args():
    parser = argparse.ArgumentParser()
    parser.add_argument("out_folder", help="Root folder to place downloaded files in.")
    args = parser.parse_args()
    return args


# # probably better off running in bash as will take ages
# def restore_backup(backup_file):
#     cmd = f"sudo -u postgres pg_restore --clean -d cacodb {backup_file}"


#   }
def main():
    args = parse_args()
    download_dir = Path(args.out_folder)
    download_dir.mkdir(exist_ok=True)

    logging.info("Running DB backup")

    if not os.path.exists(CONFIG_FILE):
        logging.error(f"failed to find config file '{CONFIG_FILE}'")
        sys.exit()

    with open(CONFIG_FILE, "r") as f:
        config = yaml.load(f, Loader=yaml.FullLoader)
    s3_config = config["s3_archive_auth"]
    bucket_name = s3_config["db_bucket"]
    del s3_config["db_bucket"]
    del s3_config["bucket"]

    s3 = boto3.resource("s3", **s3_config)
    bucket = s3.Bucket(bucket_name)

    latest_file = None
    latest_modified = None
    for obj in bucket.objects.all():
        if latest_file is None or obj.last_modified > latest_modified:
            latest_file = obj.key
            latest_modified = obj.last_modified
    logging.info(f"The latest file is: {latest_file}")
    s3_file = Path(latest_file)
    save_file = download_dir / s3_file.name
    if save_file.exists():
        logging.info("DB file already exists %s", save_file)
    else:
        bucket.download_file(latest_file, save_file)
        logging.info(f"Downloaded to {save_file}")

    # point latest.pgdump at the newest dump, replacing any existing link.
    # target is relative to the link's folder, so just use the file name
    link_f = download_dir / "latest.pgdump"
    tmp_link = download_dir / "latest.pgdump.tmp"
    if tmp_link.is_symlink() or tmp_link.exists():
        tmp_link.unlink()
    os.symlink(save_file.name, tmp_link)
    os.replace(tmp_link, link_f)
    logging.info(f"Linked {link_f} -> {save_file.name}")

    logging.info(
        f"Restore with sudo -u postgres pg_restore --clean -d cacodb {save_file}"
    )
    print(save_file.resolve())


def init_logging():
    """Set up logging for use by various classifier pipeline scripts.

    Logs will go to stderr.
    """

    fmt = "%(levelname)7s %(message)s"
    logging.basicConfig(
        stream=sys.stderr, level=logging.INFO, format=fmt, datefmt="%Y-%m-%d %H:%M:%S"
    )


if __name__ == "__main__":
    init_logging()
    main()
