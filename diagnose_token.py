from pathlib import Path
from env_loader import read_env_file, PLACEHOLDERS

base = Path(__file__).resolve().parent
env = read_env_file(base / ".env")
value = (env.get("DISCORD_TOKEN") or env.get("TOKEN") or "").strip().strip("\"'")
print("DORAEMON token diagnostic")
print(".env path:", base / ".env")
print(".env exists:", (base / ".env").is_file())
print("token key found:", bool(env.get("DISCORD_TOKEN") or env.get("TOKEN")))
print("token length:", len(value))
print("token placeholder:", value.upper() in PLACEHOLDERS)
if value:
    print("token value: hidden (never print or share bot tokens)")
