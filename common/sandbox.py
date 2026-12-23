import os
import subprocess
import sys

IMAGE = os.environ.get("SANDBOX_IMAGE", "python:3.11-slim")


def run_python(args, cwd, mounts, timeout):
    if os.environ.get("SANDBOX") != "docker":
        return subprocess.run(
            [sys.executable, "-I", *args], cwd=cwd, capture_output=True, text=True, timeout=timeout
        )
    command = ["docker", "run", "--rm", "--network", "none", "--memory", "512m", "--cpus", "1"]
    translated = list(args)
    for index, (host, guest, mode) in enumerate(mounts):
        command += ["-v", f"{host}:{guest}:{mode}"]
        translated = [a.replace(str(host), guest) for a in translated]
    command += ["-w", "/work", IMAGE, "python", "-I", *translated]
    return subprocess.run(command, capture_output=True, text=True, timeout=timeout + 30)
