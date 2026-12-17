# Treinador: site de treinos do Garmin

Site estático (GitHub Pages) com início, treinos, sono e água, metas e plano de 20 semanas. Os dados ficam **criptografados** (AES-GCM, 600 mil iterações) com a sua senha e só são abertos no navegador. A sessão do Garmin fica criptografada com uma chave separada (`TOKENS_KEY`).

## Instalar (uma vez)
1. `pip install garminconnect cryptography`
2. Na pasta do projeto: `python scripts/sync.py setup`. Ele pede a senha do site (mínimo 16 caracteres, de preferência 5 palavras aleatórias), o login do Garmin e o código MFA, se houver. No fim mostra a chave **TOKENS_KEY**: guarde-a. Cria `docs/data.enc.json` e `data/tokens.enc.json`.
3. Crie um repositório **público** e vazio no GitHub e envie tudo (`git init`, `git add .`, `git status`, `git commit`, `git branch -M main`, `git remote add origin ...`, `git push -u origin main`). Confira no `git status` que o `plan.seed.json` **não** aparece.
4. No repositório: Settings > Secrets and variables > Actions, crie dois segredos: `SYNC_PASSPHRASE` (a senha do site) e `TOKENS_KEY` (a chave do passo 2).
5. Settings > Pages > Source: **GitHub Actions**.
6. Aba Actions > atualizar > Run workflow. O endereço do site aparece no fim da execução.

## Segurança
- Os arquivos criptografados são públicos, então a senha é a única proteção: use 16 ou mais caracteres, sem relação com você, e não a envie em capturas de tela.
- Não marque "Lembrar neste aparelho" em computador compartilhado: a senha fica guardada no navegador.
- Se suspeitar de vazamento: troque a senha do Garmin, apague o repositório, crie outro e refaça o `setup`.

## Atualização
O workflow roda a cada 3 horas e pode ser disparado à mão. O Garmin não avisa quando você sincroniza, então há um atraso de até 3 horas, e o relógio precisa ter sincronizado com o app Garmin Connect. Se o Garmin bloquear o login (erro 429), espere algumas horas ou rode `python scripts/sync.py update` no seu computador com `SYNC_PASSPHRASE` e `TOKENS_KEY` definidos, e envie os arquivos com `git push`.
