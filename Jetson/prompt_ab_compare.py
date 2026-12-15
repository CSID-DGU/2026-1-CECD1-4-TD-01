"""Read-only A/B/C comparison of the live Jetson counseling prompt."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys


DEFAULT_QUESTION = "\uc624\ub298 \uc7a0\uc774 \uc798 \uc548 \uc624\ub294\ub370 \uc544\uc9c1 \ubd88\uc774 \ucf1c\uc838 \uc788\uc5b4."


def tailscale_host() -> str:
    try:
        result = subprocess.run(
            ["tailscale", "status"],
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        for line in result.stdout.splitlines():
            fields = line.split()
            if len(fields) >= 2 and fields[1] == "jetson-iot":
                return fields[0]
    except (OSError, subprocess.CalledProcessError):
        pass
    return "100.93.236.68"


def remote_program(question: str, bedtime: str, light_on: bool) -> str:
    return f'''import json
import urllib.request
from datetime import datetime, timezone

from app.health_proactive.models import AnalysisResult
from app.health_proactive.prompting import Gemma4HealthPromptBuilder
from app.health_proactive.service import _test_decision
from app.response_policy import choose_response_profile
from app.safety import compose_system_prompt

question = {json.dumps(question, ensure_ascii=True)}
bedtime = {json.dumps(bedtime)}
light_on = {light_on!r}
result = AnalysisResult(
    generated_at=datetime.now(timezone.utc),
    assessments=(),
    clusters=(),
    decision=_test_decision("bedtime_light"),
    context={{
        "expected_sleep_time": bedtime,
        "sleep_profile": {{"average_bedtime": bedtime}},
        "bedroom_light_on": light_on,
    }},
    source_status={{}},
)
sleep_prompt = Gemma4HealthPromptBuilder().build(result)
profile = choose_response_profile(question)
length_rule = "\\n\\n" + profile.instruction

def ask(system_prompt):
    messages = [{{"role": "user", "content": question}}]
    if system_prompt is not None:
        messages.insert(0, {{
            "role": "system",
            "content": system_prompt + length_rule,
        }})
    payload = {{
        "model": "onmom-gemma",
        "messages": messages,
        "max_tokens": profile.max_tokens,
        "temperature": 0.0,
        "seed": 42,
        "stream": False,
    }}
    request = urllib.request.Request(
        "http://llama:8080/v1/chat/completions",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={{"Content-Type": "application/json"}},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=180) as response:
        data = json.load(response)
    return data["choices"][0]["message"]["content"].strip()

print(json.dumps({{
    "question": question,
    "baseline": ask(compose_system_prompt(None)),
    "sleep_coach": ask(compose_system_prompt(sleep_prompt)),
    "raw_model": ask(None),
    "expected_sleep_time": bedtime,
    "bedroom_light_on": light_on,
    "persistent_data_written": False,
    "iot_executed": False,
}}, ensure_ascii=False))
'''


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "\uc82f\uc2a8 \ub370\uc774\ud130\ub97c \uc218\uc815\ud558\uc9c0 \uc54a\uace0 "
            "\uae30\ubcf8/\uc218\uba74 \ucf54\uce58/\ubb34\ud504\ub86c\ud504\ud2b8 \uc751\ub2f5\uc744 \ube44\uad50\ud569\ub2c8\ub2e4."
        )
    )
    parser.add_argument("question", nargs="?", default=DEFAULT_QUESTION)
    parser.add_argument("--host", default=None, help="Jetson Tailscale IP")
    parser.add_argument(
        "--bedtime",
        default="03:03",
        help="\ud14c\uc2a4\ud2b8 \ud3c9\uade0 \ucde8\uce68 \uc2dc\uac01",
    )
    parser.add_argument(
        "--light-off",
        action="store_true",
        help="\ud14c\uc2a4\ud2b8 \uc870\uba85\uc744 \uaebc\uc9c4 \uc0c1\ud0dc\ub85c \uc124\uc815",
    )
    parser.add_argument("--json", action="store_true", help="JSON \uc6d0\ubb38 \ucd9c\ub825")
    args = parser.parse_args()

    host = args.host or tailscale_host()
    command = [
        "ssh",
        "-o",
        "BatchMode=yes",
        "-o",
        "ConnectTimeout=10",
        f"iot@{host}",
        "docker",
        "exec",
        "-i",
        "onmom_home-gateway-1",
        "python",
        "-",
    ]
    result = subprocess.run(
        command,
        input=remote_program(args.question, args.bedtime, not args.light_off),
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if result.returncode:
        print(result.stderr.strip() or result.stdout.strip(), file=sys.stderr)
        return result.returncode

    data = json.loads(result.stdout)
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        print(f"\uc9c8\ubb38: {data['question']}\n")
        print("[A] \uae30\ubcf8 \uc0c1\ub2f4 \ud504\ub86c\ud504\ud2b8")
        print(data["baseline"])
        print("\n[B] \uae30\ubcf8 + \uc218\uba74 \ucf54\uce58 \ud504\ub86c\ud504\ud2b8")
        print(data["sleep_coach"])
        print("\n[C] \uc644\uc804 \ubb34\ud504\ub86c\ud504\ud2b8")
        print(data["raw_model"])
        light = "\ucf1c\uc9d0" if data["bedroom_light_on"] else "\uaebc\uc9d0"
        print(
            f"\n\uace0\uc815 \ud14c\uc2a4\ud2b8 \uc870\uac74: \ud3c9\uade0 \ucde8\uce68 "
            f"{data['expected_sleep_time']} / \uc870\uba85 {light}"
        )
        print(
            "DB \uae30\ub85d \uc5c6\uc74c / \ub370\uc774\ud130\uc14b \ubcc0\uacbd \uc5c6\uc74c / IoT \uc2e4\ud589 \uc5c6\uc74c"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
