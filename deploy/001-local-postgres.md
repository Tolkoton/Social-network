# 001 — локальний PostgreSQL для vitryny

**Що зробити.** Підняти PostgreSQL 16 у Docker для локального профілю проєкту `/home/lao/projects/social-network`:

- образ `postgres:16`, контейнер і том — `vitryny-pg`, `--restart unless-stopped`;
- порт лише на `127.0.0.1:5433` (контейнерний 5432), назовні не відкривати;
- база й користувач — `vitryny`, пароль — випадковий (наприклад `openssl rand -hex 24`), ніде не друкувати;
- повну адресу `postgresql://vitryny:ПАРОЛЬ@127.0.0.1:5433/vitryny` записати одним рядком у
  `/home/lao/projects/social-network/.cache/vn/local-database-url` з правами 600 (тека `.cache/` у `.gitignore`).

Приклад:

```
PW=$(openssl rand -hex 24)
docker volume create vitryny-pg
docker run -d --name vitryny-pg --restart unless-stopped -p 127.0.0.1:5433:5432 \
  -v vitryny-pg:/var/lib/postgresql/data -e POSTGRES_USER=vitryny -e POSTGRES_DB=vitryny \
  -e POSTGRES_PASSWORD="$PW" postgres:16
mkdir -p /home/lao/projects/social-network/.cache/vn
umask 077; printf 'postgresql://vitryny:%s@127.0.0.1:5433/vitryny\n' "$PW" \
  > /home/lao/projects/social-network/.cache/vn/local-database-url
chmod 600 /home/lao/projects/social-network/.cache/vn/local-database-url
```

**Успіх.** З `/home/lao/projects/social-network` команда `uv run vn about` друкує рядок `база: 127.0.0.1:5433/vitryny` і закінчується з кодом 0.

**Повернути.** Версію PostgreSQL (`docker exec vitryny-pg psql -U vitryny -tAc 'select version()'`). Пароля не повертати.

**На чому стоїть.** Технічне, слова власника не треба; власник 2026-12-26: «візьми, проаналізуй вхідні документи, візьми архітектуру і розбивай її потрохи на таски».
