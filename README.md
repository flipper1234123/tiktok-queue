# TikTok Manager – Cloud-Versand

Dieses Repo wird vom TikTok Manager auf deinem PC automatisch befüllt.
GitHub Actions schickt dir hier alle 30 Minuten fällige TikToks per Telegram – auch wenn dein PC aus ist.

- `schedule.json` – Wochenplan (schreibt der PC)
- Release `queue` – die Videos (werden nach dem Senden gelöscht)
- Secrets nötig: `TELEGRAM_TOKEN`, `TELEGRAM_CHAT_ID`

Nichts hier von Hand ändern.
