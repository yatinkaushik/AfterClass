# AfterClass Zero-Cost Closed-Beta Hosting & External Setup Guide

> **Status:** Prepared for future closed-beta deployment. **Do not provision external resources or deploy publicly until authorized.**

## 1. Is This Architecture Genuinely Zero-Cost?

Yes for software and compute/email *within free-tier quotas*, with **two important caveats**:
1. **Verification Card & Temporary Hold:** Oracle Cloud Infrastructure (OCI) requires a valid credit card at signup and typically places a **temporary authorization hold (~$100 USD / local equivalent)** that is released after verification. Prepaid, virtual, and many debit cards are rejected.
2. **Email Deliverability on Free Subdomains:** Free subdomains (`*.duckdns.org`, `*.afraid.org`) can terminate HTTPS via Let's Encrypt, **but** transactional email relays (Brevo) require DKIM/DMARC TXT records and good domain reputation to avoid `@srmist.edu.in` spam filters. A dedicated domain (~$1–$12/year) is not strictly $0, so free-subdomain email deliverability is a known blocker to test during staging.

---

## 2. Hosting Candidate: Oracle Cloud Infrastructure (OCI) Always Free

- **Official Signup:** https://www.oracle.com/cloud/free/
- **Compute:** **ARM64 Ampere A1** Always Free allowance is **2 OCPUs and 12 GB RAM** (1,500 OCPU-hours and 9,000 GB-hours/month). *(Older 4 OCPU / 24 GB Always Free allocations were reduced; exceeding 2 OCPU / 12 GB risks reclamation or charges if upgraded to Pay-As-You-Go.)*
- **Persistent Block Storage:** Up to **200 GB** total Always Free block/boot volume storage (up to 5 backups).
- **Bandwidth:** Up to 10 TB/month outbound data transfer.
- **Docker & ARM64 Compatibility:** `backend/Dockerfile` (`python:3.12-slim`) and `frontend/Dockerfile` (`node:22-alpine`, `nginx:1.27-alpine`) were built and verified on Docker Desktop (`linux/amd64` full staging runtime, plus `linux/arm64` QEMU `buildx` layer completion including `aarch64` wheels and Vite build). Live execution on physical OCI Ampere A1 ARM64 hardware remains unverified until provisioning.
- **WebSockets:** Supported natively over HTTPS (`deploy/nginx.conf` proxies `/api/v1/auth/ws` with `Upgrade` / `Connection` headers).
- **Outbound SMTP:** Port **25** is blocked globally on Always Free. Outbound **port 587** (STARTTLS) is permitted for authenticated external SMTP relays.
- **Idle Reclamation Policy:** OCI reclaims Always Free instances if 95th-percentile CPU, network, and (for Ampere A1) memory utilization stay **below 20% continuously for 7 days**.
- **Regional Capacity:** Indian regions (Mumbai/Hyderabad) frequently experience "Out of capacity" errors for Ampere A1 shapes.

---

## 3. Transactional Email: Brevo Free Tier

- **Official Signup:** https://www.brevo.com/
- **Free Tier Limits:** **300 emails/day** (combined transactional + marketing; unused quota does not roll over; includes "Sent with Brevo" footer).
- **SMTP Settings:**
  - `EMAIL_PROVIDER=smtp`
  - `SMTP_HOST=smtp-relay.brevo.com`
  - `SMTP_PORT=587`
  - `SMTP_USE_TLS=true`
  - `SMTP_USER` / `SMTP_PASSWORD`: Generated in Brevo **SMTP & API -> SMTP** (store **only** in host `.env` or secret manager; never paste into chat or commit to Git).
- **Sender & Domain Authentication:** Requires verifying the sender address and adding **DKIM** (TXT/CNAME) and **DMARC** (`_dmarc`) DNS records.

---

## 4. Domain & HTTPS (Let's Encrypt)

- **TLS Certificates:** **Let's Encrypt** (`https://letsencrypt.org/`) via Certbot (`HTTP-01` on port 80 or `DNS-01` TXT challenge) with automatic 90-day renewal.
- **Free Subdomain Evaluation:**
  - `DuckDNS` (`https://www.duckdns.org/`): Easy dynamic DNS + Let's Encrypt HTTPS, **not suitable** for Brevo DKIM/DMARC domain authentication.
  - `FreeDNS` (`https://freedns.afraid.org/`) / `ClouDNS` (`https://www.cloudns.net/`) / `EU.org` (`https://nic.eu.org/`): Support custom TXT/CNAME records for DKIM/DMARC, though shared apex reputation can still trigger university spam filters.

---

## 5. Exact External Provisioning Checklist (User Action Required Later)

1. Create OCI Always Free account (choose home region carefully; verify credit card hold policy).
2. Provision 1× Ampere A1 Ubuntu 24.04 ARM64 VM (`<= 2 OCPU`, `<= 12 GB RAM`, `<= 100 GB` boot volume) and open VCN Ingress ports `80` and `443` only (never expose `8000` or SQLite).
3. Configure DNS `A` record pointing your domain/subdomain to the VM's public IP; issue TLS cert via Certbot into `deploy/certs/`.
4. Create Brevo free account, verify sender domain/address, add DKIM/DMARC DNS records, and generate SMTP credentials.
5. On the VM, copy `.env.production.example` to `.env`, generate `SECRET_KEY` (`python3 -c "import secrets; print(secrets.token_hex(32))"`), set `BETA_INVITE_CODES`, and enter SMTP credentials directly into `.env`.
6. Run `python3 -m app.scripts.init_prod --campus-slug srm-ktr --admin-email <your-admin-email>` (sets `AFTERCLASS_INIT_ADMIN_PASSWORD` or prompts interactively; **zero** demo users).
7. Run `bash deploy/deploy.sh deploy` and verify `https://<domain>/health` and `https://<domain>/ready`.
