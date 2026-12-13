# Release del plugin Trinity

Il repository del plugin è in `$TRINITY_PLUGIN_DIR`.

- **Versione.** Sta in `.claude-plugin/plugin.json` e deve combaciare con il tag `vX.Y.Z`.
- **Bump.** `git bumpversion <X.Y.Z>` aggiorna `plugin.json`, crea il commit
  `chore(release): X.Y.Z` e il tag annotato `vX.Y.Z`, tutto in locale. La pubblicazione resta al
  passo 7 del flusso.
- **Changelog.** Se il repository non ha `CHANGELOG.md`, salta il passo 4 e la voce del changelog
  nella checklist: lo script fa solo bump e tag, e le note della GitHub Release le genera GitHub.
- **SemVer.** L'API pubblica su cui giudicare la versione sono gli hook, i comandi, le skill, i tool
  MCP e lo schema di `hindsight.config.json`.
- **Dopo il bump.** Claude Code rilegge il manifest solo al riavvio.
