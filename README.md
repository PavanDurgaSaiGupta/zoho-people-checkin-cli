# Zoho People Check-In / Check-Out (`cli-anything-zoho-checkin`)

Browser-based Zoho People (`https://people.zoho.in`) Check-In / Check-Out CLI, **MCP Connector** (Gemini / Antigravity / ChatGPT / Muse), and **Free GitHub Actions Serverless Automation** — using **normal browser login (no API tokens)** + **GPS geolocation spoofing**.

---

## Quick Setup (For You & Your Friends)

### 1. Install Locally (Once)
```bash
pip install -e ./agent-harness
playwright install chromium
```

### 2. Log In Normally & Set Your Location (Once)
```bash
# Opens a normal browser window — sign in with email/password/OTP/SSO
python -m cli_anything.zoho_checkin auth login

# Set your office/home GPS coordinates to spoof
python -m cli_anything.zoho_checkin location set --lat 17.4401 --lng 78.3489
```

### 3. Use Locally (CLI or MCP)
- **CLI**:
  ```bash
  python -m cli_anything.zoho_checkin --json status
  python -m cli_anything.zoho_checkin --json checkin
  python -m cli_anything.zoho_checkin --json checkout
  ```
- **Gemini / Antigravity / Muse (`mcp_config.json`)**:
  ```json
  {
    "zoho-checkin": {
      "command": "python",
      "args": ["-m", "cli_anything.zoho_checkin.mcp_server", "--transport", "stdio"]
    }
  }
  ```
- **ChatGPT**:
  ```bash
  python -m cli_anything.zoho_checkin.mcp_server --transport streamable-http --port 8765
  ```

---

## Free Serverless Automation (GitHub Actions — Works When PC Is Off)

Each friend simply **forks this repo**, runs `auth login` once on their PC, and adds **3 GitHub Secrets**:

1. Export your browser session on your PC:
   ```bash
   python -m cli_anything.zoho_checkin --json auth export-state
   ```
   Copy the `storage_state_b64` value.

2. In your GitHub fork → **Settings → Secrets and variables → Actions → New repository secret**, add:
   - `ZOHO_STORAGE_STATE_B64` = *(the `storage_state_b64` string)*
   - `ZOHO_LAT` = *(your latitude, e.g. `17.4401`)*
   - `ZOHO_LNG` = *(your longitude, e.g. `78.3489`)*
   - `ZOHO_URL` *(optional, defaults to `https://people.zoho.in`)*

3. Enable **Actions** in your fork. The workflow [zoho-checkin.yml](.github/workflows/zoho-checkin.yml) automatically runs:
   - **9:30 AM IST (Mon–Fri)** → `checkin`
   - **6:30 PM IST (Mon–Fri)** → `checkout`
   - Or click **Run workflow** anytime to test `status`, `checkin`, or `checkout`.

---

## Cloud MCP Hosting (Optional)
Deploy [Dockerfile](Dockerfile) to Railway, Render, or Fly.io with env vars `ZOHO_STORAGE_STATE_B64`, `ZOHO_LAT`, and `ZOHO_LNG` for an always-on `https://` MCP URL.
