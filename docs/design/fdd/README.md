# Feature Design Docs — Residencial Aurora

Os FDDs (Feature Design Docs) descrevem **como implementar uma feature específica** dentro do que o [High Level Design](../hld.md) já definiu. Eles ficam entre o HLD (visão macro) e o código: detalham contratos, fluxos em tempo de execução, erros, observabilidade e critérios técnicos, para tirar as ambiguidades antes de codar.

## Quando existe um FDD aqui

Só para as features **críticas**: as que expõem contrato público ou mexem com segurança, concorrência ou atomicidade. As outras ficam bem cobertas pelo HLD e pelos design docs.

| FDD | Feature | Garantia | Por que é crítica | Design doc (EARS e tarefas) |
| --- | --- | --- | --- | --- |
| [01](01-isolamento-apartamento.md) | Isolamento por apartamento | G2 | Segurança: é o contrato de todas as tools de dados e a defesa contra prompt injection | [05](../05-g2-sessao-apartamento.md) |
| [02](02-reserva-exclusiva.md) | Reserva exclusiva | G5 | Concorrência e atomicidade: a regra precisa valer no instante da gravação | [03](../03-g5-exclusividade.md) |
| [03](03-confirmacao-acoes.md) | Confirmação de ações | G1 | Contrato público (rota de confirmações) e maior risco técnico do desafio | [06](../06-g1-confirmacao.md) |
| [04](04-api-http.md) | API HTTP | R7 | É o contrato que o avaliador usa; qualquer desvio reprova | [08](../08-r7-api.md) |

A numeração segue a **ordem de construção**: o contrato de isolamento vem antes das tools, a gravação exclusiva vem antes da confirmação, e a API amarra tudo.

Fora daqui, de propósito: persistência (G3), regulamento (G4) e orquestração dos agentes (R1). Se alguma delas ganhar contrato público ou risco novo, ela recebe um FDD no mesmo formato.

## Divisão de responsabilidade entre os documentos

Para não ter duas fontes da verdade:

| Documento | É dono de |
| --- | --- |
| [HLD](../hld.md) | Arquitetura, componentes, modelo de ameaças, riscos do sistema |
| **FDD** (aqui) | Contratos (HTTP, tools, funções internas), fluxos detalhados, erros e fallbacks, observabilidade, critérios técnicos da feature |
| [Design docs](../README.md) | Requisitos EARS, tarefas, ondas e critério de pronto |

Quando um contrato muda, ele muda no FDD; o design doc só aponta para cá.

## Convenções

- **[spike]**: comportamento do ADK que ainda é hipótese até o spike da Onda 0 ([01](../01-spike-confirmacao.md)). O FDD é atualizado com o resultado.
- Código de exemplo é ilustrativo: mostra assinatura e intenção, não a implementação final.
- Exemplos de dados usam o estado inicial de `dados/` (101 com `RSV-1377`, 302 com `RSV-4821` e Marina Duarte).

## Estrutura de cada FDD

1. Contexto e motivação técnica
2. Objetivos técnicos
3. Escopo e exclusões
4. Fluxos detalhados e diagramas
5. Contratos públicos
6. Configurações e opções
7. Erros, exceções e fallbacks
8. Observabilidade
9. Dependências e compatibilidade
10. Critérios de aceitação técnicos
11. Riscos e mitigação
12. Anexos e referências
