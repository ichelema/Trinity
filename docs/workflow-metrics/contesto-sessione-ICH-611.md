# Contesto della sessione principale — notcursesruby, lotto ICH-611

Analisi del 2026-11-30 sulla sessione `29e74f1c` (Opus 5.5, effort `high`, thinking adattivo),
dalla ripresa alle 15:15 UTC fino a `2_work-simplify` in corso alle 18:34 UTC. Il contesto passa da
**43k a 467k token in 205 chiamate, senza compattazioni**.

## In breve

- **Il 50% del contesto (234k) entra durante l'implementazione**, dopo l'ok al piano: la sessione
  principale scrive, legge e testa da sola (141 Bash, 46 Edit, 10 Write, 1 solo subagente).
- **Il thinking resta tutto nel contesto**: 117k token, il 25% del totale, di cui 83k durante
  l'implementazione.
- **La ripresa costa 88k prima di creare il worktree**: recall, `studio-gvl.md` e lettura del
  codice.
- **Le 4 recall di Hindsight pesano circa 42k**: ognuna restituisce 7–13k token, anche con
  `max_tokens: 3000`.

## Come cresce il contesto

```figure
 token  0        100k     200k     300k     400k  467k
        ▏────────▏────────▏────────▏────────▏─────▏
 base   ████                                         43k  {dim:system prompt, tool, CLAUDE.md}
 ripresa    ████████                                 +88k  {warn:prima del worktree}
 1_create           █                                +13k
 piano               ██████                          +67k  2_work-issue fino all'ok
 implem.                   █████████████████████     +234k  {warn:metà del totale}
 simplify                                       ██   +22k  {note:in corso}
```

| Momento | Contesto |
| --- | --- |
| Avvio (`riprendi il lavoro`) | 43k |
| `1_create-worktree` | 131k |
| `2_work-issue` | 145k |
| Richiesta di review del piano a deep-reasoner | 195k |
| Ok al piano (`ok procedi`) | 212k |
| `2_work-simplify` | 446k |
| Ultima chiamata | 467k |

## Dove vanno i token

Totale della crescita, 424k oltre la base di 43k.

| Voce | Token | Quota |
| --- | --- | --- |
| Thinking del modello | 117k | 28% |
| Lettura del codice (`sed -n`, `Read`, `ugrep`, `cat`, `git diff`, `wc`) | 115k | 27% |
| Input dei tool scritti dal modello (`Edit`, `Bash`, `Write`, altri) | 49k | 12% |
| Hindsight (`recall`, `get_page`, `search_pages`) | 51k | 12% |
| Testo dei command (`1_create-worktree`, `2_work-issue`, `2_work-simplify`) | 17k | 4% |
| Report del subagente (deep-reasoner, 2 hand-back) | 12k | 3% |
| Testo per l'utente | 10k | 2% |
| Test (`timeout … rspec`, `export …`) | 11k | 3% |
| Allegati (`deferred_tools_record`, `output_style`, `prompt_snapshot`, `queued_command`) | 16k | 4% |
| Altro | 26k | 6% |

Nel solo tratto di implementazione (234k): thinking 83k, lettura del codice 63k, input di
`Edit`/`Write`/`Bash` 33k, test 11k, una recall 7k.

### Voci singole più pesanti

| Token | Fase | Voce |
| --- | --- | --- |
| 13,8k | 2_work-issue | recall «ICH-611 scroll stdplane putstr …» |
| 11,6k | ripresa | recall «ICH-609 lotto 21 release_gvl …» |
| 11,2k | ripresa | `Read memory/studio-gvl.md` |
| 9,6k | ripresa | recall «callback di resize … gemelle _nogvl» |
| 9,2k | 2_work-issue | testo del command `2_work-issue` |
| 8,2k | 2_work-issue | `git diff -- lib/ \| head -300` |
| 7,4k | 2_work-issue | recall «scelta utente costo turno GVL …» |
| 6,6k | ripresa | `cat memory/regole.md` e altri |
| 6,4k e 5,4k | 2_work-issue | report di deep-reasoner sul piano |

`lib/notcurses/plane.rb` è stato letto 17 volte a pezzi (13,8k in tutto): sono letture mirate, non
ripetute.

## Perché la sessione ha implementato da sola

`2_work-issue` delega l'implementazione a `trinity:implementer`, ma non ciò che le istruzioni del
modello riservano alla sessione. Per Opus la **concorrenza** è in quella lista, e ICH-611 tocca il
rilascio del GVL. È la regola che ha tenuto in sessione il tratto da 234k. In notcursesruby quasi
ogni lotto tocca GVL e thread, quindi il caso si ripete.

## Dove intervenire

Ordinati per risparmio sul contesto della sessione principale.

| # | Intervento | Risparmio stimato | Rischio per il workflow |
| --- | --- | --- | --- |
| 1 | Sessione nuova (o `/compact`) tra `2_work-issue` e `2_work-simplify` | ~380k all'avvio di simplify | basso |
| 2 | Implementazione dei lotti di concorrenza a `implementer`, con piano già rivisto da deep-reasoner | 150–180k | medio |
| 3 | Ripresa senza lettura del codice: l'esplorazione resta al piano di `2_work-issue` | 30–40k | basso |
| 4 | Recall più piccole e una sola per lotto | 20–25k | basso |
| 5 | `git diff --stat` e diff per file al posto di `git diff \| head -300` | 5–8k | nullo |

1. **Sessione nuova per `2_work-simplify`.** Simplify è partito con 446k di contesto, ma lavora
   sul diff della PR, e i suoi angoli girano «nello stesso contesto», senza subagenti. In una
   sessione nuova nel worktree parte da circa 45k più `memory/regole.md`. Il workflow non cambia:
   cambia solo dove lanci il command. Lo stesso vale per `2_work-verify` e
   `3_independent-review`.
2. **`implementer` anche per la concorrenza, a piano approvato.** `implementer` gira sullo stesso
   modello della sessione: non perdi capacità, perdi solo il contesto condiviso. Il piano di
   ICH-611 era già stato rivisto da deep-reasoner. La sessione principale terrebbe decisioni,
   verifica del diff e test finali. Il thinking dell'implementazione (83k) andrebbe con il
   subagente. È una modifica alla regola di orchestrazione di Opus, quindi va decisa con cura:
   l'eccezione per la concorrenza esiste per non spezzare il ragionamento su codice accoppiato.
3. **Ripresa leggera.** I passi 1–5 del `CLAUDE.md` di notcursesruby chiedono `handoff.md`,
   `memory/regole.md`, la coda di `memory/piano.md` e una recall. La lettura di `plane.rb`,
   `notcurses.c` e `studio-gvl.md` prima di `1_create-worktree` anticipa il piano: si può
   lasciare allo scoper di `2_work-issue`, che la tiene fuori dal contesto.
4. **Recall più piccole.** La prima recall, con `max_tokens: 3000`, ha restituito 21 risultati e
   24k caratteri, circa 7k token: il limite non contiene i metadati di ogni risultato (`When`,
   `Where`, entità). Con `max_tokens: 1500` e `budget: mid` il peso scende circa a metà. La regola
   «Memoria nel piano» accetta già una recall fatta prima nella stessa sessione: la ripresa e il
   lotto possono usarne una sola.
5. **Diff più stretti.** Un `git diff --stat` e poi il diff dei soli file che servono.

Il **thinking** (effort `high`) non è una leva consigliata: abbassarlo riduce la qualità del
lavoro su GVL e thread. Si riduce da solo spostando lavoro nei subagenti (intervento 2).

## Metodo

- Il contesto di ogni chiamata è `input_tokens + cache_read_input_tokens +
  cache_creation_input_tokens` dell'`usage` della risposta, deduplicata per `message.id`.
- La crescita tra due chiamate è pari agli `output_tokens` della risposta precedente più gli input
  nuovi. In 17 intervalli con thinking grande e input piccolo, la crescita coincide con gli
  `output_tokens` interi: il thinking resta nel contesto.
- L'output prende i suoi token esatti: la parte visibile è stimata a 3,2 caratteri per token, il
  resto è thinking. La crescita restante va agli input nuovi (risultati dei tool, prompt, allegati)
  in proporzione ai caratteri.
- La somma delle voci più la base dà 467.254 token, contro 467.252 reali.
