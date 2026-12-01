# Produção automática — Mente Inabalável (dezembro de 2026)

## O que esta implantação faz de verdade

1. `Criar videos biblicos diariamente - rascunhos` gera **um MP4 por dia** às 07h de Brasília (cron GitHub UTC), usando as passagens selecionadas previamente, a tradução histórica João Ferreira de Almeida de 1911 (grafia atualizada), narração Kokoro com perfil Impacto Studio 4.7, três filmagens de natureza Pixabay previamente revisadas, música instrumental gerada localmente, legendas com referência e encerramento da marca extraído do vídeo aprovado. O vídeo, SRT, créditos, metadados, linha do tempo e SHA-256 ficam disponíveis em artifact por 7 dias.
2. Segundas-feiras o conteúdo é uma história bíblica narrada com adaptação original fiel à passagem; nos demais dias, um Short com os versículos selecionados completos, sem reflexão adicional. Textos novos somente após curadoria na biblioteca `content/`.
3. Um vídeo novo começa como **rascunho** (`approved: false`, `rights_cleared: false`). A geração diária não pressupõe aprovação da obra final e não autoriza publicação automática.
4. `Aprovar e agendar video biblico gerado` recebe ID de execução, hash SHA-256 do MP4 revisado e duas confirmações explícitas (vídeo aprovado e direitos confirmados); baixa artefato do run oficial, valida a origem, as fontes, o canal, a data e o hash, e faz upload privado com `publishAt` para o horário combinado. Não é necessário criar Release ou reenviar manualmente o arquivo do chat.
5. Publicações solicitadas ao YouTube: segunda 19h, terça 12h, quinta 19h, sábado 9h, sempre horário de Brasília. Nos outros dias, a geração continua, mas os vídeos são apenas rascunhos — não há publicação programada. Esse é o calendário que o proprietário do canal definiu anteriormente.
6. Direitos de terceiros e citação bíblica: `assets/footage/approved_nature.json` fixa exatamente os 3 IDs Pixabay previamente revistos. Os textos literais são extraídos de um banco fechado do projeto. Não se baixam vídeos aleatórios ou obras musicais conhecidas. Cada publicação exige revisão concreta dos direitos para o MP4 exato.
7. O pipeline depende da disponibilidade do GitHub Actions, Pixabay, modelo TTS, FFmpeg e cotas gratuitas dessas plataformas. Um cron no GitHub pode atrasar; nunca garantir execução em um horário exato. Se uma etapa falhar, a publicação não ocorre.

## Validar o MP4 de cada dia

Abra [Actions](https://github.com/Semr3cuo/ai-motivation-studio/actions/workflows/produce-biblical-daily.yml) e a última execução bem-sucedida. Baixe `biblico-AAAA-MM-DD-revisao`, assista a `mente-inabalavel.mp4`, confira também o `.srt`, `credits.json` e `metadata.json`. O SHA-256 está no manifesto e no resumo da execução.

No [workflow de aprovação](https://github.com/Semr3cuo/ai-motivation-studio/actions/workflows/approve-generated-biblical.yml), selecione `Run workflow` na branch `main`, informe o `generation_run_id` da execução e o `approved_sha256`, marque as duas caixas de aprovação e execute. O horário da estreia é calculado automaticamente; por segurança, o vídeo precisa ser liberado com antecedência mínima de 15 minutos. O workflow bloqueia uploads para datas vencidas, arquivos alterados, dias sem postagem, outros canais e textos com edição diferente.

Depois confirme a publicação em **YouTube Studio > Conteúdo > Programado**, e confira o registro da execução no GitHub. A confirmação do workflow não impede restrições adicionais impostas pelo YouTube Data API ao projeto de OAuth.

## Capacidade e limites

- O conteúdo é **gerado automaticamente todos os dias**; a publicação **ainda é condicionada à aprovação de cada MP4**. Isso preserva a autorização que o responsável estabeleceu para revisar antes de tornar público.
- Segundas: a biblioteca inicial contém três histórias bíblicas narradas, que serão reutilizadas em rotação enquanto não forem produzidas novas. Para crescimento do canal, adicionar novos relatos e passagens periodicamente e revisar suas fontes.
- Shorts: o banco de passagens contém onze seleções verificáveis; a rotação se repetirá até receber novas passagens.
- A biblioteca das três filmagens serve de padrão estético aprovado e não é uma fonte inesgotável; variar filmagens exige revisão visual e licenças antes de usá-las. Um Short que repete muito o mesmo material pode receber baixa distribuição ou enfrentar políticas de conteúdo repetitivo da plataforma.
- O motor Kokoro mantém a mesma identidade de timbre do piloto aprovado, mas a naturalidade de cada nova narração deve ser avaliada no MP4 entregue.
- Este workflow não cria Shorts automaticamente no TikTok nem publica às quartas, sextas e domingos. Uma extensão desses canais e dias exige novas permissões e configuração.

## Sobre o Short de 01/12/2026

A primeira seleção de terça da biblioteca é Isaías 41:10. A geração foi iniciada com a mudança do script; o sucesso só estará comprovado depois de MP4 e hash presentes no artifact e o YouTube não estará agendado até a aprovação.

## Aprovação diretamente no ChatGPT

Depois de assistir ao MP4 gerado, o responsável pode enviar na conversa sua aprovação explícita do vídeo e dos direitos de uso das imagens. O assistente registra o ID da execução e o hash SHA-256 do exemplar aprovado em `queue/approval_request.json` (sem copiar o vídeo para o GitHub), e a alteração da fila dispara `Publicar Short biblico aprovado pelo chat`. Esse workflow baixa o artefato gerado no run verificado, valida a integridade, a tradução e o horário de Brasília, e envia em modo privado com agendamento futuro. Nenhum vídeo é publicado apenas pela existência de um rascunho. Nunca aprovar direitos de forma fictícia.
