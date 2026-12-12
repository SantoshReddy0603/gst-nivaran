"""Wait for an AutoScientist run: python wait_run.py <run_id>"""
import os, sys
from dotenv import load_dotenv
from adaption import Adaption
load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))
r = Adaption().autoscientist.wait_for_completion(sys.argv[1], timeout=6 * 3600)
print(r, flush=True)
