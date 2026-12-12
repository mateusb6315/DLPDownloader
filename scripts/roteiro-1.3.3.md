# Roteiro da 1.3.3

## 1.3.3-beta1 — abertura e primeiro download

1. Partir de `codex/main` em `fix/check_vendor`. Manter o MVC, a View sem serviços
   e a verificação de integridade no trabalhador existente.
2. Aplicar a pasta e os avisos de preferências na thread da interface assim que
   chegarem. Permitir editar o link, o perfil e a pasta durante a verificação.
3. Validar o pedido antes de abrir a janela de progresso. Aceitar apenas um
   pedido pendente, preservar a pasta escolhida e ignorar cliques repetidos.
4. Mostrar “Verificando ferramentas portáteis…” somente durante a espera.
   Após o sucesso e o fim da thread, mostrar “Preparando download…” na mesma
   janela. Em caso de falha, descartar o pedido e oferecer o reparo.
5. Ao cancelar a espera, continuar a verificação. Ao fechar com pedido pendente,
   aguardar a decisão do usuário mesmo se a verificação acabar durante a pergunta.

## Verificação e compilação

No Windows x64, preparar a máquina conforme o [guia de compilação](README.md#compilação-com-nuitka).
Na raiz do projeto, executar em PowerShell com a sessão gráfica ativa.

```powershell
.\.venv\Scripts\python.exe scripts\verificar.py
.\.venv\Scripts\python.exe -m pytest -q -m externo
$env:QT_QPA_PLATFORM = "windows"
.\.venv\Scripts\python.exe -m pytest -q -m interface_windows
.\.venv\Scripts\python.exe scripts\beta.py --versao 1.3.3-beta1
```

Conferir a pasta portátil, o 7z e o instalador em `releases/beta`. O build deve
validar a versão base 1.3.3, o ícone, o estado PRONTO após a verificação, os
oito perfis de mídia local e os recursos do reparador. Repetir o cenário de
download imediato e o de cancelamento na versão portátil antes da promoção.

## Desempenho e revisão para a próxima beta

- Comparar a 1.3.2 e a beta na mesma máquina, em cinco aberturas por versão.
  Registrar separadamente o tempo até os controles ficarem disponíveis e até
  PRONTO. O primeiro mede a espera para editar o pedido. O segundo inclui
  SHA-256 e a execução das quatro ferramentas.
- Se o custo estiver na leitura dos binários, comparar o bloco atual de 1 MiB
  em `manifesto.sha256` com um buffer reutilizável via `readinto`. Manter a
  checagem de cancelamento por bloco e validar adulteração com tamanho idêntico.
  Evitar cache por tamanho ou data, que pode ocultar uma alteração.
- Se a espera vier dos processos, medir cada chamada de versão antes de considerar
  paralelismo. Preservar limites de tempo, caminhos explícitos e encerramento
  da árvore. Nenhum processo deve iniciar antes da validação de todos os hashes.
- O controlador já distingue a verificação pelo estado. Evitar outro marcador
  de tipo de tarefa ou uma segunda fila. Concentrar erros no trabalhador e
  manter a validação do pedido também na entrada do serviço para chamadas sem GUI.

## Versão estável

Após validar a beta, repetir as suítes e gerar a distribuição estável com
`.\.venv\Scripts\python.exe scripts\release.py --versao 1.3.3 --zip`.
Verificar a atualização sobre a instalação estável anterior e a preservação
da pasta salva. Manter os instaladores beta e estável com identidades distintas.
