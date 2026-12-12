"""Start an AutoScientist SFT run: python train.py <dataset_id> <base_model>"""
import os, sys
from dotenv import load_dotenv
from adaption import Adaption
load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))
c = Adaption()
r = c.autoscientist.create(dataset_id=sys.argv[1], model=sys.argv[2], training_method="instruction")
print("run_id", r.id, r.status, flush=True)
