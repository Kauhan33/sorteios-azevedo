# Sorteios Azevedo

Aplicativo de sorteios da Azevedo Contábil. Roda **no próprio computador, em janela própria** (sem navegador),
com a identidade visual da marca, contagem regressiva, roleta tipo caça-níquel e revelação do ganhador com
número e nome. As listas de participantes são feitas no próprio app.

## Abrir

Dois cliques em **`Sorteios Azevedo.lnk`** (nesta pasta). Para ter o atalho na Área de Trabalho:

```powershell
powershell -ExecutionPolicy Bypass -File .\Instalar.ps1 -AreaDeTrabalho
```

Este é o modo de desenvolvimento (roda com o Python da `.venv` desta pasta).

## Instalar em outro computador

1. Gere o instalador (neste computador):

   ```powershell
   .\.venv\Scripts\python.exe ferramentas\gerar_instalador.py
   ```

   Sai em `dist\Instalar Sorteios Azevedo <versão>.exe` (cerca de 32 MB, um arquivo só).
2. Leve esse `.exe` para o outro computador (pendrive, rede) e dê dois cliques. Não precisa de Python
   nem de administrador. Como o instalador não é assinado digitalmente, o Windows pode mostrar
   "O Windows protegeu o computador": clique em **Mais informações → Executar assim mesmo**.
3. O instalador põe o programa em `%LOCALAPPDATA%\Programs\Sorteios Azevedo`, cria os atalhos
   (menu Iniciar e, se marcado, Área de Trabalho) e registra o app em **Configurações → Aplicativos instalados**.
   Precisa do WebView2 (já vem no Windows 11 e na maioria dos Windows 10); se faltar, o instalador avisa e abre o download.

- **Atualizar a versão instalada (sem Git, sem login):** botão **Verificar atualizações** no rodapé do menu. Ele consulta a
  última *release* pública do GitHub; se houver versão maior que a em uso, mostra a versão, o tamanho e as novidades, com
  **Cancelar** e **Atualizar** (nas versões até a 1.3.0 o botão se chama *Atualizar app* e baixa direto, sem perguntar).
  Confirmando, baixa o instalador novo, confere o tamanho e o
  SHA-256 (o app só aceita download por HTTPS e de servidores do GitHub; arquivo que não confere é descartado), fecha, troca
  o programa em segundos (atalhos mantidos, **listas e histórico intocados**) e abre de novo sozinho. Só funciona a partir da
  versão **1.2.0**: quem tem uma versão mais antiga instala a 1.2.0 uma vez, à mão, e dali em diante atualiza pelo botão.
  Não atualiza durante um envio de e-mails. Se algo falhar no meio, o instalador avisa e deixa o arquivo baixado para rodar à mão.
- **Publicar uma versão nova (quem desenvolve):** 1) mude `__version__` em `app/sorteios/__init__.py`; 2) rode os testes;
  3) `.venv\Scripts\python.exe ferramentas\gerar_instalador.py`; 4) faça commit e push; 5)
  `.venv\Scripts\python.exe ferramentas\publicar_release.py` (mostra o plano) e depois com `--publicar`. A release vira a
  "última versão" que o botão consulta. As notas (títulos dos commits, ou `--notas "- item"`) aparecem na tela de atualização.
- **Atualizar a pasta do projeto (com Git):** o mesmo botão, quando o app roda pela pasta do projeto: busca o `main` do
  GitHub, aplica e reinicia. Só avança se não houver nada seu sem salvar (`git status` limpo) e nada por enviar (`git push`
  em dia); senão avisa e não mexe em nada. Se o `requirements.txt` mudou, instala as dependências antes (e desfaz tudo se
  falhar). Precisa do Git instalado; o repositório é **público** (desde 15/12/2026), então não precisa de login.
- **Instalar à mão por cima:** rode o instalador da versão nova. Listas e histórico são mantidos.
- **Desinstalar:** Configurações → Aplicativos instalados → Sorteios Azevedo → Desinstalar. Remove programa e
  atalhos; os dados **ficam** (reinstalando, tudo volta).
- **Dados na versão instalada:** `%LOCALAPPDATA%\SorteiosAzevedo` (`dados\sorteios.db`, `dados\logs`,
  `temas\`). Botões "Abrir pasta de dados" e "Abrir pasta de temas" em **Temas e ajustes**.
  Essa pasta **não** entra no backup da pasta Cloud; copie o `sorteios.db` se quiser guardar.
- **Levar as listas deste computador:** com o app fechado nos dois computadores, copie `dados\sorteios.db`
  desta pasta para `%LOCALAPPDATA%\SorteiosAzevedo\dados\` de lá (substituindo).

### Levar uma lista ou um grupo para outro computador (item por item)

Não precisa copiar o banco inteiro. Cada lista e cada grupo de amigo secreto vira um arquivo:

- **Listas:** abra a lista → ícone de arquivo com seta (**Levar esta lista para outro computador**) → gera um `.slista`
  com os participantes e, se marcado, o histórico de sorteios dela (ganhadores e semente continuam verificáveis; quem já
  ganhou continua fora do "não repetir"). No outro computador: **Listas → Importar de outro PC**.
- **Amigo Secreto:** abra o grupo → mesmo ícone → gera um `.samigo` com as pessoas (nome, setor, e-mail) e, se marcado,
  **o resultado do sorteio** e quais e-mails já foram enviados. No outro computador: **Amigo Secreto → Importar de outro PC**.
  O resultado é conferido contra a semente na importação; arquivo adulterado é recusado.
- **Em massa (Temas e ajustes → Levar para outro computador):** **Exportar em massa** abre a lista de tudo o que existe
  (listas e grupos), você marca o que quer (com "Marcar todas / Desmarcar") e escolhe se leva o histórico de sorteios e o
  resultado do amigo secreto. Sai um único `.spacote`. **Importar em massa** traz tudo de uma vez: ou entra tudo ou não entra
  nada (se um item do arquivo estiver inválido, nenhum é criado).
- A importação **sempre cria um item novo**, nunca sobrescreve. Se o nome já existir, o novo recebe "(importada)".
- Os arquivos têm uma soma de verificação: arquivo cortado ou alterado é recusado com aviso.
- **Cuidado:** o `.samigo` com resultado mostra quem tirou quem para quem abrir o arquivo. Leve em pendrive ou envie só
  para quem vai usar, e apague depois. A senha do e-mail nunca vai em arquivo nenhum.

## Como usar

1. **Listas**: crie uma lista (ex.: "Confraternização 2026") e adicione as pessoas.
   - Digite *Nome* e *Detalhe* (setor, empresa…) e tecle **Enter**. O número sai sozinho (o próximo livre) ou você informa.
   - **Colar vários**: uma pessoa por linha; sem número, saem misturados. Aceita `Maria`, `Maria; Fiscal`, `12 - Maria; Fiscal` ou colunas coladas do Excel.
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

## Números e ordem da lista

Ao **importar uma planilha** ou **colar vários nomes**, quem vem sem número recebe um **misturado**, mesmo que os nomes
estejam em ordem alfabética. Número informado na planilha ou no texto é respeitado, e quem já estava na lista não muda.
Lista trazida de outro computador (`.slista`) mantém os números. Para refazer todos, use **Renumerar**. Na tabela, clique em
**Nº**, **Nome** ou **Detalhe** para ver em ordem crescente ou decrescente (só muda a tela, não os números).

## PDF dos números (para mandar aos participantes)

Em **Listas**, abra a lista e clique em **PDF dos números**. Preencha o que quiser que apareça: nome do sorteio, o que será
sorteado (um prêmio por linha), data, horário, local e um recado. Sai um PDF com a marca da Azevedo, todos os participantes
**em ordem alfabética** (sem diferenciar acento) com o número de cada um, e o setor/detalhe se você quiser. Campos em branco
não aparecem. Dá para incluir um parágrafo explicando como o sorteio funciona e deixar de fora quem já foi sorteado. O app
lembra o que você preencheu em cada lista. O PDF é gerado pelo Microsoft Edge (já vem no Windows), sem enviar nada para fora.
**Os nomes vão no arquivo:** mande só para quem participa.

## Amigo Secreto

Aba própria no menu (atalho `Ctrl+6`), separada dos sorteios de números.

1. **Novo grupo** (ex.: "Amigo secreto de Natal 2026"). Dá para escrever uma mensagem que vai junto no e-mail
   (valor sugerido, data da troca…).
2. **Cadastre as pessoas** com *Nome*, *Setor* e *E-mail*: uma a uma, **Colar vários**
   (`Nome; Setor; e-mail`, `Nome <e-mail>` ou colunas do Excel) ou **Importar planilha** (.xlsx/.csv).
   O e-mail é opcional (quem não tem só vê o resultado pelo olhinho). Mínimo de 3 pessoas.
3. **Sortear amigo secreto**: sorteio aleatório em que **ninguém tira a si mesmo, ninguém é tirado duas vezes e
   ninguém sobra**. A opção *Evitar troca direta* (ligada por padrão) impede que A tire B e B tire A.
   Depois do sorteio não dá para incluir/remover pessoas (corrigir nome, setor e e-mail continua valendo);
   **Desfazer sorteio** apaga o resultado e libera para sortear de novo.
4. **Resultado oculto**: a tela nunca mostra os pares. Cada linha tem um **olhinho cortado**; ao clicar, aparece o
   amigo secreto **só daquela pessoa**, e ele se esconde sozinho em 12 s, ao clicar em outra pessoa ou ao
   minimizar o app. O botão do escudo **Verifica** a integridade sem revelar os pares.
5. **Enviar por e-mail**: botão **E-mail** (topo) para configurar a conta de envio e testar; depois
   **Enviar e-mails** manda a cada pessoa uma mensagem só com o amigo secreto dela (quem já recebeu não recebe de
   novo; o lápis/avião da linha corrige e reenvia individualmente).

**Cuidados**

- A senha do e-mail fica no **Gerenciador de Credenciais do Windows** (só deste usuário), nunca no banco do app,
  nos logs ou no backup da pasta Cloud. O servidor, a porta e o remetente ficam no banco.
- Use uma **conta de e-mail só para isso** (ex.: `sorteios@…`): os e-mails enviados ficam na pasta *Enviados*
  dela e mostrariam todos os resultados a quem abrir. Gmail e Microsoft 365 costumam exigir *senha de aplicativo*.
- O banco guarda os pares (para o olhinho e o e-mail). Quem abrir `dados\sorteios.db` direto consegue ler; a
  proteção é da tela do app, não do arquivo.
- Atualizar uma instalação existente é automático (o banco ganha as tabelas novas na primeira abertura). Para
  levar a função a outro computador é preciso **gerar o instalador de novo**.
- Testado com um servidor SMTP local de teste; o primeiro envio real deve ser conferido com **Salvar e testar**.

## Transparência do sorteio

- O resultado é sorteado e **gravado antes da animação**. Se o palco for fechado no meio, o resultado já está
  no Histórico. A animação só encena o que já foi registrado.
- Semente de 256 bits do gerador criptográfico do sistema (`secrets`). Ninguém escolhe o resultado.
- A lista de concorrentes é gravada junto, com a impressão digital SHA-256.
- Algoritmo: Fisher-Yates parcial com índices `HMAC-SHA256(semente, posição)` e amostragem por rejeição
  (sem viés). Não depende do `random` do Python, então qualquer um pode refazer o cálculo
  (`app/sorteios/servicos/motor.py`).

## Prêmios

Em **Listas**, a faixa **Prêmios** guarda o que será sorteado naquela lista (um por linha, na ordem). É opcional.

- **Com prêmios cadastrados:** em *Preparar sorteio* eles já vêm marcados, com um ganhador para cada um. Desmarque para sortear um
  de cada vez. O prêmio aparece no palco, no Histórico, no Excel, no comprovante e no PDF dos números.
- **Quem já saiu** fica desmarcado, com o nome do ganhador. Para sortear de novo (ganhador ausente, teste), marque outra vez.
- **Sem prêmios** (ou nenhum marcado): o app pergunta o prêmio e a quantidade na hora, como antes.

## Contagem regressiva

Há dois tempos, de 3 a 30 segundos: o do **1º ganhador** e o **do 2º em diante**. Escolha em *Preparar sorteio* (vale para aquele
sorteio) ou em *Temas e ajustes → Palco* (padrão). No palco, a lista de quem já saiu mostra os mais recentes; o resto vira "+N antes".

## Sortear de novo (quando a pessoa não pode ganhar)

Com o ganhador na tela, clique em **Sortear de novo** (ou tecla `R`) e confirme. Sai só aquele ganhador: outra pessoa é sorteada
no lugar, com o mesmo prêmio, e os demais ficam como estão. Quem saiu não volta neste sorteio, mas continua podendo ganhar nos
próximos. A troca fica registrada: o Histórico mostra quem não levou, a planilha tem uma coluna para isso, o comprovante avisa que
houve novo sorteio (sem o nome, só o número) e **Verificar** refaz também essa etapa. Só dá para fazer no palco, antes de passar
para o próximo.

## Comprovante do resultado

No **Histórico**, o botão **Comprovante** gera um PDF daquele sorteio com a marca da Azevedo: prêmio, ganhadores, data, lista,
quantidade de concorrentes, o resultado da verificação, a semente e a impressão digital. Se quiser, inclui a lista de quem
concorreu (aí os nomes vão no arquivo: mande só para quem participa).

## Aviso de novidades

Na primeira abertura depois de atualizar, o app mostra o que mudou (uma vez). Os textos ficam em
`app/sorteios/servicos/novidades.py`; **ao publicar uma versão, acrescente a entrada dela** (um teste cobra isso).

## Temas mensais

O tema muda cores do app, fundo do palco (ondas e partículas), confetes e frases.
Há o **Azevedo Clássico** (`temas/azevedo`) e o **Natal Azevedo** (`temas/natal`, neve no palco). Enquanto ninguém salvar os
ajustes, dezembro usa o de Natal; para outro, escolha em **Temas e ajustes → Calendário**. Para criar o tema de um mês:

1. Copie a pasta `temas/azevedo` para, por exemplo, `temas/pascoa`. Na versão instalada, a pasta de temas é
   `%LOCALAPPDATA%\SorteiosAzevedo\temas` (botão **Abrir pasta de temas**); os temas oficiais são
   atualizados a cada instalação, então dê ao tema novo um nome próprio.
2. Edite o `temas/pascoa/tema.json`:
   - `nome`, `descricao`;
   - `cores`: `primaria`, `primaria-forte`, `primaria-suave`, `acento`, `acento-claro`, `palco-fundo`…;
   - `palco.ondas`: 3 cores (fita clara, fita escura, filete);
   - `palco.particulas.tipo`: `brilho` (sobe) ou `neve` (cai); `cores` e `quantidade`;
   - `palco.confete`: lista de cores;
   - `palco.frases`: textos da contagem e da vitória;
   - `palco.imagem_fundo`: opcional. Coloque a imagem na pasta do tema e use `"arquivo:fundo.jpg"`.
3. Reabra o app → **Temas e ajustes** → escolha o tema no mês desejado. A troca é automática.

## Dados

- Modo desenvolvimento: banco SQLite em `dados/sorteios.db`; log em `dados/logs/app.log`; exportações sugeridas em `dados/exportacoes`.
- A pasta entra no backup diário da pasta Cloud (espelho em `U:\Kauhan Roger\BKP Claude`).
- Excluir uma lista **não apaga** o histórico dos sorteios dela.
- A janela (WebView2) guarda um cache da interface em `%LOCALAPPDATA%\SorteiosAzevedo\webview`. O app **esvazia esse cache sozinho**
  sempre que a interface ou a versão muda (evita abrir sem estilo ou travado na logo depois de atualizar ou mover a pasta).
  Não guarda dados: pode apagar a pasta à vontade com o app fechado.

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
    desktop/instalacao.py    instalação por usuário: atalhos, registro, desinstalação (--desinstalar)
  ui/                        front end sem framework e sem build (ES modules)
    css/                     tokens de design, componentes, telas, palco
    js/nucleo/               ponte com o Python, templates seguros (escape), estado, modais/toasts
    js/views/                telas: início, listas, sorteio, histórico, ajustes
    js/palco/                palco.js (máquina de estados), ceu.js (canvas), confete.js, audio.js (Web Audio)
temas/<id>/tema.json         temas mensais
ferramentas/                 prepara_assets.py (logos/ícone a partir de Pictures\Midias Azevedo), servidor_dev.py,
                             gerar_instalador.py (PyInstaller: programa + instalador)
instalador/                  instalador.py e tela.html (janela do instalador, visual Azevedo)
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
