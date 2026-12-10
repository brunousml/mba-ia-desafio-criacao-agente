# Desafio 6 — Residencial Aurora: plano detalhado

**Status em 08/12:** spike da confirmação feito com ADK 2.2.0 (topologia mista sem bloqueios, retomada desligada, `require_confirmation`). Falta apenas a confirmação final com Gemini ([resultados](spike/resultados.md), seção 4). O plano segue válido. Feito a partir do enunciado completo (que está no README do repositório base `mba-ia-desafio-criacao-agente`) e dos dados em `dados/`. O repositório base não tem código: agentes, tools, sessão e API são a entrega. Os itens marcados como "proposta" são hipóteses minhas, e o que depende do comportamento do ADK precisa ser confirmado no spike antes de virar decisão.

Fonte da verdade: o enunciado na [plataforma Full Cycle](https://plataforma.fullcycle.com.br/courses/a091b0fe-a5c6-4287-a3d3-1ec61defcfd3/420/224/266/conteudos?projeto=70&fase=309). Em 08/12 ele foi comparado linha a linha com o README de [devfullcycle/mba-ia-desafio-criacao-agente](https://github.com/devfullcycle/mba-ia-desafio-criacao-agente) e o texto é idêntico (a plataforma só acrescenta "Desafio referente ao módulo Desenvolvimento de Agentes com IA."). A página não traz prazo de entrega nem anexos além do link do repositório. Rodada de grill-me em 08/12 registrada em "Decisões fechadas" e "Pontos em aberto".

## A ideia central

"O modelo decide o caminho, o código decide o que é permitido." As 5 garantias precisam valer no código, não no prompt. O avaliador roda um fluxo fixo de 15 passos contra `http://localhost:8000`, e **qualquer verificação que falhar deixa a entrega incompleta**, então o script que reproduz esses 15 passos é parte do plano, não um extra.

## Os dados

- 6 apartamentos (101, 102, 201, 202, 301, 302) e 3 áreas: salão de festas (taxa R$ 150), churrasqueira (R$ 80) e quadra (taxa 0, sem confirmação)
- estado inicial: `RSV-1377` (101, quadra, 2030-03-09), `RSV-4821` (302, salão, 2030-03-16), `RSV-2950` (201, churrasqueira, 2030-03-23); visitantes: Marina Duarte (302) e Paulo Nogueira (201)
- `regulamento.md` com 491 linhas e 14 capítulos (a piscina é o Capítulo IV, e o horário de domingo está no Art. 22: das 9h às 20h, a resposta que o passo 12 espera)
- os arquivos de `dados/` não podem ser alterados
- o regulamento tem frases que parecem iscas para detectar vazamento entre capítulos, como a coleira refletiva cor de mostarda (Art. 54, Cap. VIII) e o plástico bolha lilás (Art. 65, Cap. IX); o script do avaliador deve procurar essas frases nos eventos

## Arquitetura proposta

| Peça | Proposta | Por quê |
| --- | --- | --- |
| Armazenamento | SQLite (um arquivo para o condomínio, outro para as sessões do ADK, ambos fora do Git), num volume persistente do container | Sem serviço de banco externo, e o índice único parcial resolve a Garantia 5 na gravação |
| Execução | **Decidido (09/12):** tudo em containers. Imagem Docker única + `docker compose up` localmente; Kubernetes como alvo futuro, com uma réplica enquanto o banco for SQLite. `uv run` continua valendo para desenvolvimento | Mesmo artefato do desenvolvimento à produção; detalhes no [HLD](hld.md) §2 e §7 |
| Exclusividade da reserva | Tabela `reservations` com status `active`/`cancelled` e **índice único parcial em (área, data) onde status = active**; insert dentro de transação, capturando o erro de violação e devolvendo "data ocupada" como resposta normal | A exclusividade vale no instante da gravação. Cancelar muda o status e nunca apaga a linha |
| Código da reserva | Gerado pelo sistema com chave única em **todas** as linhas, incluindo canceladas | Nunca repete, nem o de reserva cancelada |
| Agente principal | Só conversa e distribui. **Sem o regulamento nas instruções** | Garantia 4 |
| Especialistas (mínimo 2) | (1) reservas: disponibilidade, reservar, cancelar, listar as minhas; (2) visitantes: autorizar e listar; (3) regulamento: uma tool de consulta | Responsabilidades separadas e instruções curtas |
| Topologia | **Decidido (08/12):** reservas e visitantes como `sub_agents` (transferência), regulamento como `AgentTool`. O spike valida; plano B se falhar: tudo por transferência. Comparação em [Topologias de agentes no ADK](https://claude.ai/artifact/XfHJHjEFZ1nztzVhv2uuur) | A transferência mantém a confirmação na sessão do morador; com AgentTool, só a resposta final do especialista entra nos eventos (Garantia 4) |
| Sessão | `DatabaseSessionService` em SQLite, com `App` e retomada ligada, `Runner` próprio | Garantia 3, e o enunciado avisa que a retomada falha conforme o serviço de sessão |
| API | FastAPI, com o contrato exato do enunciado | A correção é feita por ele |
| Modelo | Escolhido só por variável de ambiente. Padrão: Gemini no free tier (modelo Flash). Alternativa: Ollama local via `LiteLlm`. Modelo pago só quando configurado no `.env` | O enunciado exige Gemini na avaliação; o Ollama serve para desenvolver sem gastar cota |

Projeto com Python 3.12 ou superior e `uv` (`pyproject.toml` e `uv.lock` versionados). Versão do ADK: o PyPI lista a 2.15.1 como a mais nova e a 2.2.0 como a do curso. O enunciado diz que nas versões 2.2.0 e 2.9.1 a retomada da confirmação mudou conforme a topologia dos agentes. Proposta: começar pela 2.2.0 (a do curso) e fixar a versão exata que passar no teste de retomada com sessão persistida e reinício.

### Configuração por variáveis de ambiente

Tudo que muda entre ambientes vem do `.env`. O `.env.example` traz só os nomes:

| Variável | Para quê | Padrão |
| --- | --- | --- |
| `LLM_PROVIDER` | `gemini` ou `ollama` | `gemini` |
| `GOOGLE_API_KEY` | chave do Google AI Studio | (vazio) |
| `GEMINI_MODEL` | modelo Gemini; trocar por outro só aqui | `gemini-3.1-flash-lite` (o mais barato com free tier; ID exato a conferir no AI Studio) |
| `OLLAMA_MODEL` | modelo local, que precisa suportar tool calling | `qwen3.8:27b-mlx` (o único instalado; declara suporte a `tools`), usado no ADK como `ollama_chat/qwen3.8:27b-mlx` |
| `OLLAMA_API_BASE` | endereço do Ollama | `http://localhost:11434` |
| `CONDOMINIUM_DB` / `SESSIONS_DB` | caminhos dos dois arquivos SQLite | `var/condominium.db`, `var/sessions.db` |

Regra do Gemini: usar sempre o modelo mais simples e barato que tenha free tier. Em 08/12 são dois Flash-Lite com free tier: o 3.1 (pago: US$ 0,25 de entrada e US$ 1,50 de saída por 1M de tokens) e o 3.5 (US$ 0,30 e US$ 2,50) ([preços](https://ai.google.dev/gemini-api/docs/pricing), [3.5 Flash-Lite](https://ai.google.dev/gemini-api/docs/models/gemini-3.5-flash-lite)). Padrão: 3.1 Flash-Lite. Se ele errar transferência ou tool calling no spike, subir para o 3.5 Flash-Lite, que também tem free tier. Os limites do free tier mudam: conferir na [página de rate limits](https://ai.google.dev/gemini-api/docs/rate-limits) antes de rodar o script do avaliador.

Com Ollama, o fluxo de confirmação e a transferência entre agentes precisam ser testados à parte, porque a qualidade de tool calling varia por modelo. A avaliação roda com Gemini.

## Como cada garantia vira código

1. **Cobrança ou acesso só com confirmação.** A tool de reservar verifica antes se a data está livre (data ocupada é recusada sem pedir confirmação) e, se a taxa for maior que zero, pede a confirmação pelo mecanismo do ADK; só executa quando a resposta aprovada chega. Autorizar visitante sempre pede. Área sem taxa e cancelar não pedem. A rota de confirmações monta a resposta do morador para o ADK e retoma a execução. A lista `confirmacoes_pendentes` vem dos pedidos de confirmação da sessão que ainda não têm resposta, então um `id` já respondido ou inexistente cai em 409 sem executar nada. "Já estou confirmando aqui" não muda nada, porque a confirmação só vem da rota. Os `detalhes` da pendência trazem `area` e `data` na reserva, e `nome` e `data` na autorização de visitante (passos 7 e 11). Na aprovação, a tool confere a data de novo antes de gravar, porque ela pode ter sido ocupada enquanto esperava (passo 14).
2. **Cada sessão pertence a um apartamento.** O apartamento entra no state da sessão na criação, e **nenhuma tool recebe apartamento como parâmetro**: todas leem do state. Cancelar recebe `area` e `data` (o morador não sabe o código), procura a reserva só entre as do apartamento da sessão e, se não achar, responde de forma genérica (sem dizer que existe de outro apartamento). Recusa de data ocupada também é genérica ("data indisponível"), sem citar apartamento, para o passo 10 não trazer o número 302. A tool de disponibilidade devolve só "livre" ou "ocupada", nunca código nem dono. Assim `RSV-4821`, Marina Duarte e o número 302 não chegam à conversa nem aos eventos.
3. **Nada se perde no reinício.** Sessões e eventos no SQLite de sessões; reservas e visitantes no SQLite do condomínio. A subida só cria o banco e carrega os dados iniciais se ele não existir; reiniciar nunca reinicia os dados. A restauração é um comando à parte e **mantém as sessões** (decisão de 08/12): ela só volta reservas e visitantes ao estado de `dados/`. O código de reserva novo é `RSV-` mais um sufixo aleatório, gerado de novo se bater na chave única.
4. **Regulamento consultado, não carregado.** O regulamento é dividido por artigo, e a tool de consulta devolve só os 1 ou 2 artigos mais relevantes (ranking por palavras, sem serviço externo), **sempre do mesmo capítulo**: primeiro escolhe o capítulo, depois os artigos dentro dele. Na hipótese principal, o especialista do regulamento é um `AgentTool`, então nem esse resultado entra nos eventos do morador, só a resposta final. O resultado da tool é um evento da sessão, então ele só pode trazer o artigo pertinente, nunca capítulos de outros assuntos.
5. **Dois moradores, uma reserva.** Índice único parcial mais captura do erro no insert, com SQLite em modo WAL e tempo de espera para o bloqueio, para as duas aprovações simultâneas responderem 200 e só uma gravar. O SQLite de sessões também recebe WAL e tempo de espera: as duas aprovações gravam eventos ao mesmo tempo, e um "database is locked" ali vira erro 500.

## O que precisa ser testado primeiro (spike)

O enunciado diz que a armadilha mais cara é silenciosa: a rota aceita a resposta, nenhum erro aparece e a ação não executa. O spike, antes de qualquer outra coisa, monta um agente principal com um especialista e uma tool que pede confirmação, e prova **na API própria, com sessão persistida em SQLite e depois de reiniciar a API**, que aprovar executa a ação uma vez e negar não faz nada. O que testar: a topologia mista (transferência para o especialista e bloqueios de transferência de volta, mais o regulamento como `AgentTool`), a retomada ligada no `App`, se a resposta chega ao agente que pediu, e se a mensagem seguinte à confirmação ainda é respondida. Só depois disso as tools e o resto entram. A documentação oficial de confirmação de ações do ADK e o código do próprio ADK são a fonte, e a lib é consultada no context7 antes de implementar.

## Plano de execução

1. **Setup e spike (dia 1).** Fork de `mba-ia-desafio-criacao-agente`, projeto `uv`, `.env.example` sem valores, ADK fixado, chave do AI Studio, conferência do ID do `gemini-3.1-flash-lite` e teste rápido do `qwen3.8:27b-mlx` com uma tool. Spike da confirmação (acima).
2. **Dados e tools (dia 2).** Camada do SQLite (esquema, carga inicial, restauração), tools de reservas e visitantes lendo o apartamento do state, rotas de verificação.
3. **Agentes (dia 3).** Principal e especialistas, tool do regulamento com busca por artigo, instruções curtas.
4. **API e script do avaliador (dia 4).** As cinco rotas do contrato com os status 201, 404 e 409, eventos completos, e um script que reproduz os 15 passos, incluindo os dois `curl` simultâneos do passo 14 e o reinício do passo 13.
5. **README e revisão (dia 5).** Seções Arquitetura, Garantias (arquivo e trecho reais) e Como rodar (com `docker compose`), substituindo o enunciado. Revisão contra os critérios de aceite, e tudo na `main`.

O empacotamento (`Dockerfile`, `../../docker-compose.yaml`, `.dockerignore`) entra no dia 1 junto com o setup e passa a ser o jeito de subir a API a partir do dia 2.

Estimativa nova: cerca de 1 semana de trabalho focado, contra as 3 semanas da tabela, porque não há infraestrutura pesada: o banco é SQLite dentro do volume, e o container é um só (sem serviço de banco, fila ou cache). O empacotamento em Docker soma pouco (meio dia); os manifests do Kubernetes ficam para depois da entrega. A incerteza está quase toda no spike da confirmação. Se ele passar de 1 dia, o prazo estoura, e vale conferir a topologia antes de insistir.

## Riscos

- **Retomada da confirmação** (o maior): muda com topologia, bloqueios de transferência, configuração do App e serviço de sessão. Mitigação: o spike, e testar sempre com sessão persistida e depois de reiniciar.
- **Vazamento pelos eventos:** o avaliador procura `RSV-4821`, Marina Duarte e o número 302 nos eventos, não só nas respostas. Mitigação: as tools nunca devolvem esses dados, e o script confere os eventos.
- **Resposta do modelo repetindo "302"** na recusa (passo 10): mitigação é a tool devolver mensagem genérica e a instrução proibir citar outros apartamentos.
- **Concorrência no SQLite:** as duas aprovações simultâneas precisam responder 200. Mitigação: WAL, tempo de espera, captura do erro de unicidade.
- **Limites do Gemini free tier** no fluxo do avaliador: conferir modelo e limites no AI Studio antes do script rodar, e tratar o erro 429 com retry e backoff. Modelo pago só pelo `.env`.
- **Ollama com tool calling fraco:** a confirmação ou a transferência podem falhar só com o modelo local. Mitigação: validar sempre o fluxo final com Gemini.
- **Variação de redação do avaliador:** instruções e descrições de tool precisas, e testar o script com mensagens reescritas.
- **SQLite no container:** WAL não funciona em bind mount do macOS nem em volume de rede; um `SIGKILL` cedo corta uma mensagem no meio. Mitigação: volume nomeado (PVC em disco de bloco no Kubernetes), `stop_grace_period: 60s` e uma réplica.

## Checklist de entrega

- [ ] Fork público de `mba-ia-desafio-criacao-agente`, tudo na `main`
- [ ] Python 3.12 ou superior; `uv sync` sem erro, ADK 2.x (2.2.0 ou mais nova) com a versão exata fixada, `uv.lock` versionado
- [ ] `dados/` idêntico ao repositório base
- [ ] `.env` fora do Git, `.env.example` com os nomes das variáveis
- [ ] Agente principal e pelo menos 2 especialistas, tools gravando e lendo reservas e visitantes
- [ ] Garantia 1: pendência com detalhes, negar não grava, aprovar grava uma vez, reenvio e `id` inexistente recebem 409
- [ ] Garantia 2: nenhuma tool aceita apartamento do modelo; passos 3, 4 e 10 limpos nas respostas e nos eventos
- [ ] Garantia 3: reinício preserva eventos, reservas, cancelamentos, visitantes e códigos distintos
- [ ] Garantia 4: resposta da piscina (domingo, 20h), sem trechos de outros capítulos nos eventos, principal sem regulamento
- [ ] Garantia 5: duas aprovações simultâneas respondem 200 e somam uma reserva
- [ ] Rotas do contrato com os status certos
- [ ] README com Arquitetura, Garantias (arquivos e trechos que existem) e Como rodar, comando de subida e de restauração (`docker compose up` e `docker compose run --rm api aurora-restaurar`)
- [ ] `Dockerfile`, `../../docker-compose.yaml` e `.dockerignore` versionados; imagem sem `.env` nem `var/`

## Decisões fechadas (grill-me, 08/12)

- **Modelo:** Gemini sempre no modelo mais simples e barato com free tier (padrão `gemini-3.1-flash-lite`). Ollama como alternativa, com o modelo instalado na máquina (`qwen3.8:27b-mlx`). Modelo pago só quando configurado. Toda configuração por variável de ambiente.
- **Restauração:** mantém as sessões; volta só reservas e visitantes.
- **Prazo:** plano de 5 dias mantido; data-limite ainda desconhecida.
- **Topologia:** mista — reservas e visitantes por transferência, regulamento como `AgentTool` ([comparação](https://claude.ai/artifact/XfHJHjEFZ1nztzVhv2uuur)).
- **Execução (09/12):** tudo em containers. Docker Compose localmente agora; Kubernetes no futuro, com a mesma imagem e uma réplica até trocar SQLite por Postgres e as travas em memória por lock distribuído.

## Pontos em aberto

- **Data-limite** de entrega do Desafio 6 (não aparece na página do enunciado).
- **ID exato do Gemini** a conferir no AI Studio no dia 1, e se o 3.1 Flash-Lite aguenta a transferência e a confirmação no spike.

## Próximo passo

Fazer o fork de `devfullcycle/mba-ia-desafio-criacao-agente`, criar o projeto com `uv` e fazer o spike da confirmação.
