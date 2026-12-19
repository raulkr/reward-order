"""Harbor agent for fixed JSON controls. No model calls."""
import json
import os
import shlex
from pathlib import Path
from harbor.agents.nop import NopAgent

class Replay(NopAgent):
    @staticmethod
    def name():
        return "report-replay"

    async def run(self, instruction, environment, context):
        spec = json.loads(Path(os.environ['REPLAY_SPEC']).read_text())
        report = spec['cases'][os.environ['REPLAY_ID']]['report']
        payload = shlex.quote(json.dumps(report, allow_nan=False))
        result = await environment.exec(command=f"printf %s {payload} > /app/output/report.json")
        if result.return_code:
            raise RuntimeError('Cannot submit control report')
