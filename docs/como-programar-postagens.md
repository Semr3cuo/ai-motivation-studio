# Postagens automáticas — Mente Inabalável

## Política editorial
- Segunda-feira 19h (horário de Brasília): **vídeo longo**, ~5 minutos, relatando acontecimentos narrados na Bíblia. Narrativa fiel às passagens, referências bíblicas completas. Não inventar falas como se estivessem no texto.
- Terça-feira 12h: Short com versículo completo.
- Quinta-feira 19h: Short com versículo completo.
- Sábado 9h: Short com versículo completo.
- Tradução: edição histórica João Ferreira de Almeida 1911, conferida com a fonte, **não ARA**.
- Voz firme e marcante; cenas naturais coerentes; legendas sincronizadas; instrumental original/licenciado; encerramento com falcão dourado.

## O que está automatizado de fato
O workflow `.github/workflows/schedule-approved-biblical.yml` verifica a fila quatro vezes por semana e, **somente se já houver um vídeo aprovado, disponibilizado no GitHub, com direitos verificados**, confere SHA-256, credenciais/canal e envia o MP4 inicialmente privado com o campo de publicação futura do YouTube. A publicação é delegada ao próprio YouTube.

Os disparos acontecem aproximadamente 1h43 antes do horário do vídeo; a hora de publicação é a indicada na tabela. GitHub Actions pode atrasar ou omitir eventos de cron; por segurança, atrasos excessivos e horários já vencidos são bloqueados.

**Ainda NÃO está automatizado:** a criação semanal de roteiros e MP4s inéditos, a revisão jurídica dos direitos das cenas e a aprovação editorial. O workflow não publica se a fila estiver vazia/desabilitada. Nenhuma nova publicação foi confirmada pelo YouTube.

## Preparar cada vídeo aprovado
1. Produzir o MP4 final; assistir ao arquivo **exato** e conferir fatos, texto, tradução, direitos de filmagem, marcas e pessoas. No vídeo longo, distinguir narrativas bíblicas de interpretações e evitar declarações de comprovação histórica externa.
2. Registrar as fontes/licenças das filmagens. Para cada item em `credits`, informar `title` (opcional), `author`, `license`, `license_url`, `source` e `rights_reviewed: true` somente após revisão real.
3. Calcular o SHA-256 do MP4 aprovado com `sha256sum arquivo.mp4` ou `Get-FileHash arquivo.mp4 -Algorithm SHA256` no PowerShell.
4. Disponibilizar o MP4 em um release do repositório com tag própria e informar o nome do asset. **Atenção:** este repositório é público; arquivos enviados a releases públicos ficam acessíveis antes do lançamento. Para sigilo de pré-estreia, migrar os assets para repositório/armazenamento privado e adaptar o workflow antes de usá-lo.
5. Editar somente o arquivo do dia escolhido em `queue/monday.json`, `tuesday.json`, `thursday.json` ou `saturday.json`:
   - `enabled: true`, `approved: true`, `rights_cleared: true` (apenas após aprovação explícita e verificação real)
   - `release_tag`, `asset_name`, `video_sha256`
   - `channel_id: UCxOFjW_MRwbakr9364KreTQ`
   - `translation: João Ferreira de Almeida 1911`
   - `title` e `description` específicos do vídeo
   - `credits` verificados
6. Aguarde o disparo do calendário. Também há execução manual por `workflow_dispatch` com escolha do dia em **Programar videos biblicos aprovados no YouTube**.
7. Verifique o log de Actions e a aba **Conteúdo > Programado** do YouTube Studio. Se houver falha, não presuma que o vídeo não foi enviado: confira Studio antes de tentar novamente.
8. Após a publicação, desativar a entrada ou substituí-la por **outro vídeo inteiramente aprovado**; a checagem de SHA evita duplicidade do mesmo MP4.

## Credenciais e restrições
Actions secrets: `YOUTUBE_CLIENT_ID`, `YOUTUBE_CLIENT_SECRET` e `YOUTUBE_REFRESH_TOKEN`. O workflow não expõe esses valores nos arquivos do repositório.

A API do YouTube pode limitar uploads feitos por projetos de API não verificados ao modo privado. Mesmo que o GitHub termine a execução com sucesso, confira se o YouTube realmente aceitou o agendamento e publica na data correta. A verificação do OAuth sozinha não é um teste de upload.

## Status do Short Salmos 121:1–2 aprovado
O arquivo aprovado foi gerado na conversa do ChatGPT, não está salvo como release/artefato reconhecido pelo workflow e ainda não tem uma revisão final dos direitos das cenas registrada na fila. **Portanto, a fila permanece com `enabled: false`, e a automação não o publicará sozinha.**

O workflow antigo de postagem motivacional foi desativado para evitar publicação acidental de conteúdo fora da diretriz bíblica.


## Estreia aprovada — Salmos 121:1–2 (segunda-feira, 30/11/2026)
A entrada `queue/monday.json` foi preenchida com aprovação do responsável, créditos/licenças conferidos e SHA-256 exato do MP4 `6f5b2cc48b2658ddc6dcd67ac0f350e6fbdad440296d3e353dd55c66702cccbc`. Esta entrada é uma **exceção de estreia curta**. Nas segundas subsequentes, o calendário continuará reservado a vídeos longos sobre histórias bíblicas.

**Ação externa ainda necessária:** criar um GitHub Release no repositório (https://github.com/Semr3cuo/ai-motivation-studio/releases/new) com tag `biblico-salmos-121-1911-v49`, anexar EXATAMENTE o MP4 `Mente_Inabalavel_Salmos_121_1-2_Almeida_1911_v49.mp4` (sem recompressão nem alteração), e só então clicar em `Publish release`. O arquivo está no pacote entregue nesta conversa. Não marque `Set as a pre-release` como substituto de direitos: a entrada permanece sujeita à revisão já registrada, e o release público expõe o arquivo antes da data do YouTube.

O evento `release.published` aciona automaticamente o workflow, que compara a tag do release com a fila, verifica SHA-256 e créditos e faz upload privado com o campo de estreia às 19h em Brasília. Para o lançamento em 30/11, o Release precisa ser publicado **com mais de quinze minutos de antecedência das 19h**. O GitHub também realiza uma tentativa via cron às 17h17, se o Release já existir. Se o vídeo ainda não estiver disponível ou houver falha, o workflow aborta sem inventar sucesso.

Confirmar em YouTube Studio que a publicação foi efetivamente aceita; projetos de API sujeitos a auditoria podem manter vídeos privados mesmo após `publishAt`. Não adicionar novos vídeos à fila semanal até atualizar os arquivos e aprovar cada versão.
