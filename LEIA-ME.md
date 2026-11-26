# Sorteios Azevedo

Aplicativo de sorteios da Azevedo Contábil. Roda **no próprio computador, em janela própria** (sem navegador),
com a identidade visual da marca, contagem regressiva, roleta tipo caça-níquel e revelação do ganhador com
número e nome. As listas de participantes são feitas no próprio app.

## Abrir

Dois cliques em **`Sorteios Azevedo.lnk`** (nesta pasta). Para ter o atalho na Área de Trabalho:

```powershell
powershell -ExecutionPolicy Bypass -File .\Instalar.ps1 -AreaDeTrabalho
```

Em outro computador: copie a pasta (sem `.venv` e sem `dados`, se quiser começar do zero) e rode o
`Instalar.ps1`. Precisa de Python 3.12+ e do WebView2, que já vem no Windows 10/11.

## Como usar

1. **Listas**: crie uma lista (ex.: "Confraternização 2026") e adicione as pessoas.
   - Digite *Nome* e *Detalhe* (setor, empresa…) e tecle **Enter**. O número sai sozinho (1, 2, 3…) ou você informa.
   - **Colar vários**: uma pessoa por linha. Aceita `Maria`, `Maria; Fiscal`, `12 - Maria; Fiscal` ou colunas coladas do Excel.
   - **Importar planilha** (.xlsx ou .csv): reconhece colunas *Nº / Nome / Setor* (ou deduz, sem cabeçalho).
   - **Renumerar**: refaz os números sem lacunas (ordem atual, alfabética ou aleatória).
   - **Exportar**: gera um Excel formatado da lista.
2. **Sortear agora**: escolha a lista, o prêmio, quantos ganhadores e a duração da contagem (3 a 30 s).
   "Não repetir ganhadores" deixa de fora quem já ganhou naquela lista.
3. **Palco** (abre em tela cheia):

   | Tecla | Ação |
   |---|---|
   | `Espaço` / `Enter` | começar a contagem · revelar o próximo ganhador · novo sorteio |
   | `F` | liga/desliga tela cheia |
   | `M` | liga/desliga o som |
   | `Esc` | sai do palco |

   Sequência: **contagem regressiva** (anel dourado, batidas de coração, clímax nos 3 últimos segundos)
   → **roleta** (cada dígito gira e trava, nomes passando) → **revelação** (número na medalha, nome letra a
   letra, confetes e fanfarra). Com vários ganhadores, cada um tem uma contagem curta (3-2-1).

   Dica para projetor/TV: arraste o app para a tela do projetor e abra o palco; a tela cheia usa o monitor
   onde a janela está.

4. **Histórico**: todos os sorteios, com **Verificar** (refaz o cálculo e prova que o resultado não foi
   alterado) e **Exportar para Excel**.

## Transparência do sorteio

- O resultado é sorteado e **gravado antes da animação**. Se o palco for fechado no meio, o resultado já está
  no Histórico. A animação só encena o que já foi registrado.
- Semente de 256 bits do gerador criptográfico do sistema (`secrets`). Ninguém escolhe o resultado.
- A lista de concorrentes é gravada junto, com a impressão digital SHA-256.
- Algoritmo: Fisher-Yates parcial com índices `HMAC-SHA256(semente, posição)` e amostragem por rejeição
  (sem viés). Não depende do `random` do Python, então qualquer um pode refazer o cálculo
  (`app/sorteios/servicos/motor.py`).

## Temas mensais

O tema muda cores do app, fundo do palco (ondas e partículas), confetes e frases.
Hoje existe só o **Azevedo Clássico** (`temas/azevedo`). Para criar o tema de um mês:

1. Copie a pasta `temas/azevedo` para, por exemplo, `temas/natal`.
2. Edite o `temas/natal/tema.json`:
   - `nome`, `descricao`;
   - `cores`: `primaria`, `primaria-forte`, `primaria-suave`, `acento`, `acento-claro`, `palco-fundo`…;
   - `palco.ondas`: 3 cores (fita clara, fita escura, filete);
   - `palco.particulas.tipo`: `brilho` (sobe) ou `neve` (cai); `cores` e `quantidade`;
   - `palco.confete`: lista de cores;
   - `palco.frases`: textos da contagem e da vitória;
   - `palco.imagem_fundo`: opcional. Coloque a imagem na pasta do tema e use `"arquivo:fundo.jpg"`.
3. Reabra o app → **Temas e ajustes** → escolha o tema no mês desejado. A troca é automática.

## Dados

- Banco SQLite em `dados/sorteios.db`; log em `dados/logs/app.log`; exportações sugeridas em `dados/exportacoes`.
- A pasta entra no backup diário da pasta Cloud (espelho em `U:\Kauhan Roger\BKP Claude`).
- Excluir uma lista **não apaga** o histórico dos sorteios dela.

## Arquitetura

```
app/
  main.py                    janela nativa (pywebview + WebView2), log, instância única
  sorteios/
    config.py                caminhos (SORTEIOS_DADOS troca a pasta de dados)
    dominio/modelos.py       entidades (dataclasses) e contratos de entrada validados (pydantic)
    infra/banco.py           SQLite: WAL, transações atômicas, migrações versionadas (user_version)
    infra/repositorios.py    todo o SQL (unit of work: o serviço controla a transação)
    servicos/                regras de negócio: listas, sorteios, motor auditável, planilhas, temas
    ponte/api.py             API exposta ao front end; envelope {ok, dados | erro} e validação
    desktop/windows.py       integração Windows: ícone na barra, instância única, encaixe na tela
  ui/                        front end sem framework e sem build (ES modules)
    css/                     tokens de design, componentes, telas, palco
    js/nucleo/               ponte com o Python, templates seguros (escape), estado, modais/toasts
    js/views/                telas: início, listas, sorteio, histórico, ajustes
    js/palco/                palco.js (máquina de estados), ceu.js (canvas), confete.js, audio.js (Web Audio)
temas/<id>/tema.json         temas mensais
ferramentas/                 prepara_assets.py (logos/ícone a partir de Pictures\Midias Azevedo), servidor_dev.py
tests/                       pytest do núcleo (motor, listas, sorteios, planilhas, temas, API)
```

Sons: todos sintetizados em tempo real (Web Audio), sem arquivos de áudio.

## Desenvolvimento

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q tests
.\.venv\Scripts\python.exe app\main.py --debug      # abre com as ferramentas do desenvolvedor (F12)
```

`ferramentas/servidor_dev.py --demo` abre a interface num navegador comum, ligada ao mesmo back end
(útil para mexer no visual). Use `SORTEIOS_DADOS` apontando para uma pasta de teste.
