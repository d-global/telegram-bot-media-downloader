# Security / Безопасность

## Scope and trust model

This is an invitation-only self-hosted application for trusted users, not an anonymous public download endpoint. A valid invitation is single-use, expires after seven days, and does not grant administrator privileges. The administrator should review and revoke access when necessary. Use a new dedicated bot token and dedicated VM, not a server with sensitive workloads.

Initial HTTPS URLs are restricted to recognized platforms and path patterns. Initial DNS answers must be public unicast addresses or IPv4 FakeIP addresses in 198.18.0.0/15 for compatibility with DNS-based proxy routing. The FakeIP exception does not establish that the eventual destination is public. Other nonpublic answers are rejected. Named extractors are used rather than the generic extractor. These are defense-in-depth checks, not a complete SSRF defense: redirects, downstream CDN requests, DNS changes and external programs are not constrained by the preflight. The downloader and local API also share a runtime trust boundary; do not treat them as isolated from a compromised downloader.

Before real use, configure egress isolation at the VM/host firewall or equivalent network boundary. Deny access from this workload to management interfaces, host services, metadata endpoints, private/link-local/reserved destinations and sensitive networks, including IPv6. Allow only the necessary DNS resolver, the dedicated local API endpoint and outbound Internet traffic required for supported sources and Telegram. If using FakeIP, allow its range only through a trusted proxy/router that enforces destination restrictions; otherwise keep that range blocked at the network boundary. Never route FakeIP to sensitive internal services. Do not expose the Bot API port. Verify these restrictions from the workload, including redirects and container traffic. Docker port isolation alone does not provide egress isolation. Do not apply a generic firewall recipe to an existing production host.

## Resource limits

One worker, bounded queue, per-user outstanding task, 1.9 GB output, 30-minute media duration (missing duration rejected), process timeout, per-file OS limit, periodic aggregate work-directory budget and disk reserve, and retained spool admission limit. Final output duration is checked locally with ffprobe. Aggregate checks are periodic and are not filesystem quotas: allow extra headroom and use a quota/dedicated disk for a hard limit. Temporary uncertain uploads are retained for 24 hours and swept between jobs. Limit 100 pending invitations. No automatic external package upgrades.

## Credentials and reporting

Keep tokens, API hashes, SQLite, logs, owner IDs and backups private. If exposed, rotate credentials and review access. Report security issues through GitHub private vulnerability reporting if enabled; otherwise request a private reporting channel without sharing exploit details or credentials in a public issue. Include version, affected deployment method, minimal redacted reproduction and impact.

## Русский

Бот предназначен для доверенных пользователей по приглашению. Проверка исходного URL и DNS не защищает от всех перенаправлений, смены DNS и запросов сторонних загрузчиков. Для совместимости с FakeIP бот принимает DNS-ответы IPv4 из 198.18.0.0/15; это не подтверждает публичность конечного адреса. Разрешайте этот диапазон на сетевом уровне только через доверенный маршрутизатор или прокси, который ограничивает конечные назначения. Остальные непубличные DNS-ответы блокируются. Обязательна отдельная сетевая изоляция от домашней или корпоративной сети, включая IPv6; Docker сам по себе этого не гарантирует. Не открывайте порт локального API наружу. Храните ключи и резервные копии в закрытом каталоге. При сообщении об уязвимости используйте приватный канал, не публикуйте токены и персональные данные.
