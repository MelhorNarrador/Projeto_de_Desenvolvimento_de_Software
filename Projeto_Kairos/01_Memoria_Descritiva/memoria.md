# Memória Descritiva - Kairos

## a. Identificação

| Campo | Valor |
|---|---|
| **Nome do projeto** | Kairos - Sistema Distribuído de Despacho de Emergências |
| **Ano letivo** | 2026/2027 |
| **Semestre** | 1.º semestre (5.º semestre da Licenciatura em Engenharia Informática) |
| **Unidades curriculares** | Projeto de Desenvolvimento de Software; Engenharia de Software; Segurança Informática; Sistemas Distribuídos; Inteligência Artificial |
| **Docentes** | Miguel Boavida (Projeto de Desenvolvimento de Software); Rui Ramos (Engenharia de Software); Sérgio Nunes (Segurança Informática); Pedro Rosa (Sistemas Distribuídos); Samuel Gomes (Inteligência Artificial) |

## b. Resumo

A Kairos é um sistema distribuído de despacho de emergências médicas, desenvolvido no âmbito do projeto multidisciplinar do 5.º semestre da Licenciatura em Engenharia Informática do IADE.

Numa emergência, o tempo até à chegada do socorro é determinante, e parte desse tempo perde-se antes de o meio sair, à espera que a chamada chegue a quem despacha e a decidir que ambulância enviar e por onde. Quando essa decisão depende apenas do operador, a ambulância mais próxima em linha reta pode não ser a mais rápida pelas estradas, e uma ocorrência leve pode ficar com o meio de que um caso grave vai precisar logo a seguir. Além disso, uma central de emergência não pode parar, e um sistema que dependa de um único servidor é um ponto único de falha.

A Kairos responde a estes dois problemas. Para **decidir melhor**, o operador regista cada ocorrência (localização, nome da vítima, breve descrição e nível de gravidade, numa escala de cinco níveis inspirada na Triagem de Manchester) e o sistema atribui automaticamente o meio. A decisão combina dois algoritmos de Inteligência Artificial implementados pelo grupo. O A* calcula o tempo de chegada de cada meio sobre a rede de estradas real do OpenStreetMap, a partir da posição GPS da ambulância. Um problema de satisfação de restrições (CSP) decide que meio vai para cada ocorrência, minimizando o tempo de chegada ponderado pela gravidade, e um mecanismo de envelhecimento garante que uma ocorrência leve não fica esquecida. A atribuição demora 0,1–0,6s em carga normal.

Para **nunca parar**, o sistema corre num cluster Kubernetes (k3s) com três máquinas no Google Cloud. Todos os componentes estão replicados em máquinas diferentes, ingress, frontend, API e base de dados PostgreSQL (CloudNativePG) com uma primária e duas réplicas, bastando a confirmação síncrona de uma delas para cada escrita. A API não guarda estado, pelo que qualquer réplica atende qualquer pedido. A base de dados garante que uma ocorrência confirmada ao operador nunca se perde e que um meio nunca é atribuído a duas ocorrências ao mesmo tempo, através de uma atualização condicional. As alterações chegam aos operadores e às unidades em tempo real, por WebSockets. Na queda da máquina com a base de dados primária, as escritas voltam em ~24s, sem perda nem duplicação de ocorrências.

A segurança acompanha toda a solução, comunicação cifrada (HTTPS e WSS), autenticação com tokens JWT e palavras-passe guardadas com bcrypt, autorização por perfil e por distrito verificada no servidor, cifra do nome da vítima e da descrição da ocorrência (RGPD) e registo de auditoria de todas as atribuições.

O sistema foi pensado para ser multipaís, os distritos são apenas uma divisão dos dados, pelo que a mesma solução pode ser usada com outras divisões regionais.

O projeto foi desenvolvido em três entregas, a conceção, o protótipo a funcionar no cluster e, por fim, a versão final, com a segurança completa, a redução do tempo de recuperação após falhas e a demonstração prática dos mecanismos de tolerância a faltas.

## c. Contexto

### i. Problema abordado

| Problema | Consequência |
|---|---|
| Não se sabe com exatidão quanto tempo cada meio demora a chegar | O meio mais próximo em linha reta pode não ser o mais rápido pelas estradas |
| As ambulâncias não têm GPS ligado à central e a informação passa por rádio | A central não sabe onde está cada viatura e a tripulação não recebe a missão por escrito |
| A rota depende do conhecimento do condutor | Numa zona que não conhece, o condutor pode escolher um caminho mais lento |
| As ocorrências são tratadas uma de cada vez | Um caso leve pode ficar com o meio de que um caso grave vai precisar |
| A central depende de um único servidor | Se o servidor falhar, deixa de haver despacho |

### ii. Motivação

A escolha do tema nasce da experiência pessoal de um dos elementos do grupo. Quem já ligou para o 112 conhece a espera, primeiro até a chamada ser ligada a quem decide o socorro, depois até a ambulância chegar, sem saber se a ajuda vem a caminho.

O despacho de emergências é também um caso em que a distribuição é **requerida**, e não apenas opcional, a disponibilidade e a integridade dos dados têm impacto direto na vida das pessoas. Este contexto permite aplicar, de forma justificada, os conceitos centrais de sistemas distribuídos (replicação, consistência, concorrência, deteção de falhas e recuperação) e oferece problemas reais para os algoritmos de procura e de satisfação de restrições lecionados em Inteligência Artificial.

### iii. Objetivos

- Desenvolver uma plataforma web responsiva para o operador da central e para as unidades de emergência.
- Atribuir automaticamente meios a ocorrências através de um CSP, com prioridade à gravidade.
- Calcular rotas e tempos de chegada pela rede de estradas real através do A*.
- Garantir que nenhuma ocorrência confirmada se perde e que um meio nunca é atribuído a duas ocorrências.
- Manter o serviço disponível perante a falha de qualquer componente ou de uma máquina inteira.
- Proteger os dados pessoais e controlar o acesso por perfil e por distrito.
- Demonstrar experimentalmente a tolerância a faltas através de testes de falha com métricas.

## d. Processo

### i. Metodologia utilizada

O projeto segue uma metodologia ágil baseada em **Kanban**, com um quadro no Trello (Backlog → To Do → Doing → Blocked → In Review → Done) e um limite de duas tarefas em curso por pessoa. O código é gerido no GitHub, todas as alterações entram por *pull request* revisto por outro elemento do grupo. O trabalho foi organizado em três marcos, um por entrega, todos concluídos:

| Marco | Data | Objetivo | Estado |
|---|---|---|---|
| Entrega 1 – Conceção | 11/10/2026 | Problema, requisitos, modelação, arquitetura, modelo de faltas, relatório v1 | Concluído |
| Entrega 2 – Protótipo | 15/11/2026 | Cluster Kubernetes, base de dados replicada, API, A* e CSP, primeiros testes de falha | Concluído |
| Entrega 3 – Versão final | 20/12/2026 | Segurança (JWT, autorização, cifra), idempotência, redução do tempo de failover, testes de falha finais, demonstração | Concluído |

### ii. Ferramentas utilizadas

GitHub (código e revisões), GitHub Actions (construção das imagens), Trello (quadro Kanban), Visual Studio Code, Postman (testes à API), Headlamp (observação do cluster), k3d (cluster local de ensaio), Discord (comunicação), Figma (diagramas) e Canva (apresentações).

### iii. Tecnologias utilizadas

| Camada | Tecnologias |
|---|---|
| Frontend | HTML, JavaScript, Leaflet, OpenStreetMap, Photon (pesquisa de moradas), WebSockets |
| Backend | Python, FastAPI, psycopg 3, PyJWT, bcrypt, cryptography (Fernet) |
| Inteligência Artificial | A* e CSP implementados em Python, OSMnx, usado apenas para exportar o grafo de estradas |
| Base de dados | PostgreSQL 17.4, CloudNativePG 1.30.2 |
| Infraestrutura | Docker, Kubernetes (k3s), Traefik, nginx, cert-manager, Let's Encrypt, Google Cloud |

### iv. Estrutura da equipa

| Elemento | Responsabilidade principal |
|---|---|
| Pedro António | Arquitetura distribuída, infraestrutura Kubernetes, tolerância a faltas |
| Mateus Reis | -- |
| Francisco Abecasis | -- |
| Deolindo Soares | -- |

## e. Resultados

### i. Descrição da solução desenvolvida

A solução final corre num cluster k3s com três máquinas virtuais no Google Cloud, uma por zona da região europe-southwest1. O fluxo principal é o seguinte:

1. O operador, autenticado por token JWT, regista a ocorrência num formulário.
2. A API verifica o perfil e o distrito, cifra o nome da vítima e a descrição e grava a ocorrência na base de dados primária, que a copia para uma réplica antes de confirmar.
3. O A* calcula os tempos de chegada e o CSP escolhe o meio.
4. A atribuição é gravada só se o meio ainda estiver livre.
5. Todas as réplicas da API são avisadas pela base de dados (LISTEN/NOTIFY) e enviam a alteração, por WebSocket, ao operador e à unidade.

| Componente | Réplicas |
|---|---|
| Ingress (Traefik) | 2 |
| Frontend (HTML, JavaScript e Leaflet) | 2 |
| API (FastAPI) | 3 |
| PostgreSQL (CloudNativePG) | 1 primária + 2 réplicas, uma delas síncrona |
| Operador CloudNativePG | 3, um por máquina |
| CoreDNS | 3, um por máquina |

### ii. Funcionalidades principais

- Registo de ocorrências com nível de gravidade (5 níveis), sem duplicados mesmo quando o pedido é repetido durante uma falha.
- Atribuição automática do meio (CSP + A*), com prioridade pela gravidade e envelhecimento das ocorrências que esperam.
- Mapa em tempo real para o operador, missão, rota e estados da missão no telemóvel da unidade.
- Autenticação JWT e autorização por perfil e por distrito em todos os endpoints.
- Cifra dos dados pessoais das vítimas e registo de auditoria.
- Tolerância à falha de uma máquina, sem perda de ocorrências confirmadas.

### iii. Contributos relevantes

- Integração de IA (A* e CSP) com uma arquitetura distribuída num problema real de despacho.
- Garantia de consistência na atribuição concorrente através da própria base de dados, sem componentes adicionais.
- Modelo de faltas explícito, com cenários de falha demonstrados e medidos.
- Redução do tempo de recuperação após a queda da máquina com a base de dados primária de ~137s para ~24s, através da atualização do CloudNativePG e da afinação dos tempos de deteção.
- Solução independente do país, com a divisão regional tratada como dados.

## f. Reflexão

### i. Lições aprendidas

- Uma ligação TCP a uma máquina morta não dá erro, fica em silêncio. Encontrámos o mesmo problema em três camadas diferentes, no *pool* da API, na ligação de tempo real e na replicação da base de dados.
- O tempo de recuperação é a soma dos temporizadores em série (deteção do nó, eleição de líder, lease da primária, verificação de prontidão), e cada líder escondido acrescenta mais um.
- Os testes de falha encontraram problemas que a conceção não previa, pontos únicos de falha, ocorrências duplicadas, ligações presas e líderes na mesma máquina.
- Delegar a coordenação (eleição de líder, consenso) a componentes testados foi mais seguro do que a implementarmos nós.

### ii. Limitações

- A reatribuição de meios para casos mais graves e o apoio de distritos vizinhos não foram implementados.
- A gestão de utilizadores e unidades pela interface não foi implementada, as contas são criadas diretamente na base de dados.
- O endereço HTTPS aponta só para a primeira máquina, se esta cair o acesso faz-se pelos IPs das outras.
- Durante um failover da base de dados, as leituras também ficam indisponíveis (~24s no caso típico, ~50–55s no pior caso medido).
- Desativar um utilizador só tem efeito quando o token expira (até 12h).
- O sistema não suporta a falha simultânea de duas máquinas.
- O A* usa a velocidade máxima de cada via, sem dados de trânsito.

### iii. Trabalho futuro

- Reatribuição de meios a caminho para ocorrências mais graves e apoio de distritos vizinhos.
- Gestão de utilizadores e unidades pelo administrador e página de acompanhamento para quem pede socorro.
- Load balancer à frente das três máquinas e leituras a partir das réplicas durante o failover.
- Tokens de curta duração com *refresh*, para desativar utilizadores de imediato.
- Integrar dados de trânsito em tempo real nos pesos do grafo de estradas.
- Distribuir as máquinas por vários centros de dados, para tolerar a falha de um local inteiro.
