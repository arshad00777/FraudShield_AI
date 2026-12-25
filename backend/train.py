"""Print held-out evaluation metrics independently of the web server."""
import argparse
import json
from .model import FraudModel

if __name__ == "__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--advanced",action="store_true")
    args=p.parse_args()
    print(json.dumps(FraudModel(advanced=args.advanced).info,indent=2))
