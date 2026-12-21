---
description:
  Come i command del workflow seguono la CI di GitHub Actions di una PR. Non è un command da
  lanciare
user-invocable: false
disable-model-invocation: true
---

# CI della PR

Vale solo se il repository ha una CI su GitHub Actions, cioè file in `.github/workflows/`: senza CI
salta questo file. Ogni command legge questa introduzione e la sezione che cita.

Lo stato della CI è quello delle run di GitHub Actions sull'ultimo commit pushato della PR
(`<sha>`). Non usare `gh pr checks`: mostra anche gli status pubblicati da altri, come
`trinity/review`, che la review pubblica alla fine, e il loro rosso sembrerebbe una CI rossa.

```bash
gh run list -R "<owner/repo>" --commit <sha> --json databaseId,workflowName,status,conclusion,url
gh run watch -R "<owner/repo>" <databaseId> --exit-status   # segue una run fino alla fine
gh run view -R "<owner/repo>" <databaseId> --log-failed     # le righe dei job rossi
```

## Dopo un push

Alla fine di un command che ha fatto push non aspettare la CI. Scrivi all'utente che la CI è in
corso e non verificata, con il link della run, oppure che la run non c'è ancora. La run continua da
sola: un push successivo la cancella solo se il workflow usa `cancel-in-progress` e la run è ancora
in corso.

## Controllo senza attesa

Guarda lo stato una volta, senza aspettare. Se una run è rossa, fermati e mostrala con le righe dei
job rossi. Se è in corso o non c'è ancora, prosegui.

## Durante la review

Lancia subito il reviewer e intanto segui la CI in background con `gh run watch`. Se la run non c'è
ancora, controlla `gh run list` ogni 15 secondi, per al massimo 10 minuti, poi seguila. Prima di
mostrare il report guarda l'esito: una run rossa va nel report insieme ai finding, e il round di fix
la corregge. Prima di suggerire il passo dopo il merge segui la CI fino alla fine, come chiedono le
«Condizioni di merge» di `3_independent-review.md`.
