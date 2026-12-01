# diadois

**O dia zero planeja. O dia dois cuida do projeto que já existe.**
*Day zero plans. Day two takes care of the project you already have.*

[Português](#português) · [English](#english)

```mermaid
flowchart LR
  A["/diadois:scan<br/>raio-x e nota"] --> B["/diadois:docs<br/>documentação real"]
  B --> C["/diadois:tasks<br/>backlog"]
  C --> D["/diadois:next<br/>uma tarefa segura"]
  D --> E["/diadois:sync<br/>docs em dia"]
  E --> C
  A -. novo no código .-> F["/diadois:tour"]
```

## Português

### O problema

A maior parte do trabalho acontece em código que já existe: sem README, com comandos que ninguém lembra e riscos escondidos. O diadois lê o projeto, mede o que dá para medir e documenta **somente o que está no código**.

### Comandos

| Comando | O que faz |
|---|---|
| `/diadois:scan` | Stack, comandos, nota de 0 a 100, possíveis segredos, variáveis sem documentação e TODOs. Só leitura |
| `/diadois:docs` | Gera `README.md`, `ARCHITECTURE.md`, `TASKS.md` e `CLAUDE.md` a partir do código. `--project` cria também o `PROJECT.md` |
| `/diadois:tasks` | Transforma achados, TODOs e seu objetivo em um backlog priorizado |
| `/diadois:next` | Faz a próxima tarefa: mede antes, protege com teste, muda pouco, confere |
| `/diadois:sync` | Mostra onde a documentação ficou desatualizada e corrige só aquilo |
| `/diadois:tour` | Tour guiado para quem chegou agora no código. Só leitura |

Há também o subagente somente leitura `diadois:cartographer`, para mapear projetos grandes por partes.

### Instalação

```bash
claude plugin marketplace add lenivalestevao/diadois
claude plugin install diadois@diadois
```

Para testar a partir de um clone:

```bash
claude --plugin-dir ./diadois
```

### A nota de saúde

Calculada por um script, não por opinião: a mesma pasta gera a mesma nota.

| Item | Peso |
|---|---|
| Testes | 20 |
| Nenhum possível segredo | 20 |
| README | 15 |
| CI | 10 |
| Comandos de rodar e testar | 10 |
| LICENSE, .gitignore, variáveis documentadas, poucos TODOs, CLAUDE.md | 5 cada |

Itens de código (testes, CI, comandos) só contam quando há código. Com um possível segredo, a nota fica no máximo em 59.

O scanner também funciona sozinho, inclusive no CI:

```bash
python3 scripts/scan.py --root . --format md
python3 scripts/scan.py --root . --fail-under 70
```

### Privacidade e segurança

- O scanner usa só a biblioteca padrão do Python, não acessa a rede, não executa o código do projeto e não escreve nada.
- Valores de possíveis segredos nunca aparecem no relatório. Isso não garante que o Claude não leia os arquivos: ao usar os comandos, o conteúdo lido segue as regras do seu Claude Code.
- A detecção de segredos é por padrões. Ela **pode deixar passar** coisas e pode dar alarme falso. Não substitui uma ferramenta dedicada.

### diazero + diadois

| | diazero | diadois |
|---|---|---|
| Ponto de partida | Uma ideia | Um projeto existente |
| Base do plano | Entrevista | Arquivos do repositório |
| Medição | Auditoria pelo modelo | Script com nota reproduzível, mais auditoria |

O `TASKS.md` usa o mesmo formato, então os dois funcionam juntos.

## English

### The problem

Most work happens in code that already exists: no README, commands nobody remembers and hidden risks. diadois reads the project, measures what can be measured and documents **only what is in the code**.

### Commands

| Command | What it does |
|---|---|
| `/diadois:scan` | Stack, commands, 0-100 health score, possible secrets, undocumented variables and TODOs. Read-only |
| `/diadois:docs` | Writes `README.md`, `ARCHITECTURE.md`, `TASKS.md` and `CLAUDE.md` from the code. `--project` adds `PROJECT.md` |
| `/diadois:tasks` | Turns findings, TODOs and your goal into a prioritized backlog |
| `/diadois:next` | Does the next task: baseline, protect with a test, change little, check |
| `/diadois:sync` | Shows where the docs went stale and fixes only that |
| `/diadois:tour` | Guided tour for newcomers. Read-only |

It also ships the read-only `diadois:cartographer` subagent for mapping large projects.

### Install

```bash
claude plugin marketplace add lenivalestevao/diadois
claude plugin install diadois@diadois
```

### Requirements

Claude Code. Python 3.8+ for the health score (without it the commands read the files directly and report no score).

### Safety

The scanner is standard-library only, never uses the network, never runs project code and never writes files. It does not print suspected secret values. Secret detection is pattern based: it can miss things and raise false alarms.

### Development

```bash
python3 -m unittest discover -s tests
claude plugin validate .
```

## Licença / License

MIT © Leni Junior
