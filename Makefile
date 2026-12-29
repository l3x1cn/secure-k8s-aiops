# Bez „Entering/Leaving directory” także przy make -C i w sub-make: cele, które wypisują wartość
# (make grafana-password), dają na stdout samą wartość i nadają się do podstawienia w powłoce.
# Musi stać przed pierwszym $(shell): po nim GNU make 4.4 ignoruje tę flagę przy make -C.
MAKEFLAGS += --no-print-directory

# Narzędzia w wersjach z mise.toml mają pierwszeństwo przed systemowymi,
# także gdy mise nie jest aktywowane w powłoce.
export PATH := $(shell mise bin-paths 2>/dev/null | tr '\n' ':')$(PATH)

# Wersje chartów i obrazów zewnętrznych (T03, T04).
include platform/versions.env

CLUSTER_NAME := secure-k8s-aiops
KUBE_CONTEXT := kind-$(CLUSTER_NAME)
CILIUM_CHART := oci://quay.io/cilium/charts/cilium
PROMETHEUS_OPERATOR_CRDS_CHART := oci://ghcr.io/prometheus-community/charts/prometheus-operator-crds
KUBE_PROMETHEUS_STACK_CHART := oci://ghcr.io/prometheus-community/charts/kube-prometheus-stack
LOKI_CHART := oci://ghcr.io/grafana-community/helm-charts/loki
ALLOY_CHART := oci://ghcr.io/grafana/helm-charts/alloy
# Obrazy budowane w projekcie (w deploy/base bez tagu; overlay local ustawia :dev, a overlay cloud tag sha-<7 znaków> z digestem z GHCR).
# CI (.github/workflows/images.yml, T10) publikuje je w GHCR z tagiem sha-<7 znaków SHA commita>; IMAGE_REPO jest też w env tego workflow i jako OWN_IMAGE_REPO w tests/security/test_pod_security.py: zmieniaj razem.
IMAGE_REPO := ghcr.io/l3x1cn/secure-k8s-aiops
# Namespace'y z Deploymentami aplikacji (etykieta app.kubernetes.io/part-of=secure-k8s-aiops), na które czeka deploy.
APP_NAMESPACES := shop loadgen aiops intruder monitoring

.PHONY: doctor lint unit gitleaks manifests trivy-config up down cluster namespaces secrets observability images deploy test-security test status urls grafana-password hubble-ui hubble-relay prometheus alertmanager report

# Sprawdza narzędzia z mise.toml, dostęp do Dockera bez sudo, pamięć Dockera, Docker Buildx, openssl i limity inotify.
doctor:
	@bash scripts/doctor.sh

# Kontrole CI (T06, T15): każdy cel to jeden job w .github/workflows/ci.yml (trivy-config to drugi krok joba manifests); lokalnie te same polecenia i wersje z mise.toml.
# Lint i formatowanie Pythona (job lint): ruff, reguły w pyproject.toml; obejmuje też notebooki i bloki ```python w plikach .md (README, docs/):
# od ruff 0.16 `ruff format` domyślnie formatuje je w Markdownie, więc PR tylko z dokumentacją z niesformatowanym blokiem nie przejdzie lint.
lint:
	ruff check
	ruff format --check

# Testy jednostkowe bez klastra (job unit): testpaths w pyproject.toml. --locked: błąd, gdy uv.lock nie pasuje do pyproject.toml.
# Wynik JUnit w reports/junit-unit.xml (job unit wysyła go jako artefakt unit-reports do raportu testów, T31); stary znika przed przebiegiem.
unit:
	@mkdir -p reports && rm -f reports/junit-unit.xml
	uv run --locked pytest --junitxml=reports/junit-unit.xml

# Sekrety w całej historii HEAD (job secrets): gitleaks z domyślnymi regułami; --redact ukrywa wartości w logu.
# Commity scalające są skanowane względem pierwszego rodzica (--diff-merges=first-parent): bez tego gitleaks
# pomija ich diff, a treść dodana przy rozwiązywaniu konfliktu nie byłaby sprawdzona.
# Tylko historia HEAD (w PR: main + commity PR), więc sekret na innej gałęzi nie blokuje cudzych PR.
gitleaks:
	gitleaks git --no-banner --redact --verbose --log-opts="--diff-merges=first-parent HEAD" .

# Manifesty (job manifests): kustomize build każdego overlayu z deploy/overlays → kubeconform -strict, a spec każdego
# PrometheusRule → promtool check rules; overlay cloud jest obowiązkowy i przechodzi też kontrakt z T29, który
# rozpoznaje obrazy projektu po IMAGE_REPO (scripts/manifests.sh).
manifests:
	@IMAGE_REPO='$(IMAGE_REPO)' bash scripts/manifests.sh

# Bramka Trivy dla manifestów (T15, drugi krok joba manifests): trivy config deploy/ przez scripts/trivy.sh; wyniki ze
# wszystkimi poziomami w reports/trivy/config.json i config.sarif. Kod 1 przy znalezisku HIGH albo CRITICAL
# albo przy wpisie .trivyignore bez uzasadnienia i daty przeglądu albo przy komentarzu trivy:ignore w deploy/. Obrazy skanuje workflow Images
# (lokalnie: bash scripts/trivy.sh image <nazwa> <obraz>).
trivy-config:
	@bash scripts/trivy.sh config

# Cała platforma jedną komendą: klaster → namespace'y i sekrety → charty obserwowalności → obrazy → aplikacje, na końcu adresy.
# Namespace'y i sekrety tworzy observability przez zależność secrets.
# Idempotentny: na działającym klastrze niczego nie zmienia ani nie restartuje.
up:
	$(MAKE) --no-print-directory cluster
	$(MAKE) --no-print-directory observability
	$(MAKE) --no-print-directory images
	$(MAKE) --no-print-directory deploy
	@$(MAKE) --no-print-directory urls

# Usuwa klaster kind razem ze wszystkim, co w nim działa; bez klastra też kończy się sukcesem.
# Obrazy :dev zostają w Dockerze, więc następne make up ich nie przebudowuje od zera.
down:
	kind delete cluster --name '$(CLUSTER_NAME)'

# Klaster kind z Cilium i Hubble. Idempotentny: istniejącego klastra nie tworzy ponownie,
# a helm upgrade --install doprowadza CRD i Cilium do wersji i digestów z platform/versions.env.
# Obraz węzłów: KIND_NODE_IMAGE z platform/versions.env (--image nadpisuje obraz wszystkich węzłów).
# CRD prometheus-operator (ServiceMonitor) muszą istnieć przed instalacją Cilium.
# Po Cilium stosuje NetworkPolicy Hubble (platform/cilium/hubble-networkpolicy.yaml): do Relay tylko z Hubble UI.
cluster:
	@if kind get clusters | grep -qx '$(CLUSTER_NAME)'; then \
		echo "Klaster $(CLUSTER_NAME) już istnieje."; \
	else \
		kind create cluster --name '$(CLUSTER_NAME)' --image '$(KIND_NODE_IMAGE)' --config platform/kind/cluster.yaml; \
	fi
	helm upgrade --install prometheus-operator-crds $(PROMETHEUS_OPERATOR_CRDS_CHART)@$(PROMETHEUS_OPERATOR_CRDS_CHART_DIGEST) \
		--version $(PROMETHEUS_OPERATOR_CRDS_VERSION) \
		--kube-context $(KUBE_CONTEXT) --namespace kube-system --wait
	helm upgrade --install cilium $(CILIUM_CHART)@$(CILIUM_CHART_DIGEST) \
		--version $(CILIUM_VERSION) \
		--kube-context $(KUBE_CONTEXT) --namespace kube-system \
		--values platform/cilium/values.yaml --wait --timeout 10m
	kubectl --context $(KUBE_CONTEXT) apply -f platform/cilium/hubble-networkpolicy.yaml
	cilium status --context $(KUBE_CONTEXT) --wait
	kubectl --context $(KUBE_CONTEXT) wait --for=condition=Ready nodes --all --timeout=5m
	@echo "Klaster gotowy. Hubble UI: make hubble-ui. Hubble CLI: make hubble-relay (osobny terminal), potem hubble observe."

# Namespace'y z etykietami Pod Security (deploy/base/namespaces.yaml); muszą istnieć przed sekretami i chartami.
namespaces:
	kubectl --context $(KUBE_CONTEXT) apply -f deploy/base/namespaces.yaml

# Sekrety aplikacji (scripts/secrets.sh): tworzy tylko brakujące; wartości nie trafiają na dysk ani na ekran.
secrets: namespaces
	@bash scripts/secrets.sh '$(KUBE_CONTEXT)'

# kube-prometheus-stack w monitoring (T16): Prometheus, Alertmanager, Grafana (NodePort 30300), kube-state-metrics, node-exporter.
# Potem Loki (T17): tryb SingleBinary, usługa loki.monitoring.svc:3100; źródło Loki w Grafanie dodają wartości kube-prometheus-stack.
# Na końcu Grafana Alloy (T17, DaemonSet): logi podów i zdarzenia z shop, loadgen, aiops i intruder do Lokiego; Role w tych
# namespace'ach, więc namespace'y (zależność secrets → namespaces) muszą istnieć przed instalacją.
# Wersje i digesty z platform/versions.env, wartości w deploy/observability/values/; CRD instaluje make cluster.
# Grafana czyta hasło admina z Secretu grafana-admin, więc sekrety muszą istnieć przed instalacją.
# ServiceMonitory aplikacji, reguły nagrywające i alertów oraz Mailpit stosuje make deploy (deploy/base, deploy/observability).
observability: secrets
	helm upgrade --install kube-prometheus-stack $(KUBE_PROMETHEUS_STACK_CHART)@$(KUBE_PROMETHEUS_STACK_CHART_DIGEST) \
		--version $(KUBE_PROMETHEUS_STACK_VERSION) \
		--kube-context $(KUBE_CONTEXT) --namespace monitoring \
		--values deploy/observability/values/kube-prometheus-stack.yaml --wait --timeout 10m
	helm upgrade --install loki $(LOKI_CHART)@$(LOKI_CHART_DIGEST) \
		--version $(LOKI_VERSION) \
		--kube-context $(KUBE_CONTEXT) --namespace monitoring \
		--values deploy/observability/values/loki.yaml --wait --timeout 10m
	helm upgrade --install alloy $(ALLOY_CHART)@$(ALLOY_CHART_DIGEST) \
		--version $(ALLOY_VERSION) \
		--kube-context $(KUBE_CONTEXT) --namespace monitoring \
		--values deploy/observability/values/alloy.yaml --wait --timeout 10m

# Obrazy :dev budowane z korzenia repozytorium (workspace uv) i ładowane do węzłów kind.
# --provenance=false: atestacja BuildKit w magazynie obrazów containerd psuje kind load (kubernetes-sigs/kind#3795).
# Ta sama lista obrazów jest w matrixach jobów build, push i sarif w .github/workflows/images.yml, w deploy/overlays/local/kustomization.yaml (images:, newTag: dev) i w deploy/overlays/cloud/kustomization.yaml (images:, newTag i digest z GHCR): zmieniaj razem.
images:
	docker build --provenance=false -f services/frontend/Dockerfile -t $(IMAGE_REPO)/frontend:dev .
	docker build --provenance=false -f services/orders/Dockerfile -t $(IMAGE_REPO)/orders:dev .
	docker build --provenance=false -f chaos/Dockerfile -t $(IMAGE_REPO)/fault-runner:dev .
	docker build --provenance=false -f aiops/Dockerfile -t $(IMAGE_REPO)/anomaly-detector:dev .
	kind load docker-image --name '$(CLUSTER_NAME)' $(IMAGE_REPO)/frontend:dev $(IMAGE_REPO)/orders:dev $(IMAGE_REPO)/fault-runner:dev $(IMAGE_REPO)/anomaly-detector:dev

# Overlay local (namespace'y, RBAC, NetworkPolicy i aplikacje) przez kustomize z mise.toml, jak walidacja manifestów w CI (T06),
# potem rollout Deploymentów aplikacji. Błąd kustomize daje pusty strumień, na którym kubectl apply też kończy się błędem.
deploy:
	kustomize build deploy/overlays/local | kubectl --context $(KUBE_CONTEXT) apply -f -
	@for ns in $(APP_NAMESPACES); do \
		kubectl --context $(KUBE_CONTEXT) -n $$ns rollout status deployment \
			-l app.kubernetes.io/part-of=secure-k8s-aiops --timeout=5m || exit 1; \
	done

# Testy bezpieczeństwa (T26) na klastrze z make up: każdy test z markerem security w tests/ (RBAC T11,
# NetworkPolicy T12 i T26, Pod Security T13, sekrety T14; test_secrets.py działa też bez klastra), z tym samym
# kontekstem kubectl co pozostałe cele. Wyniki: reports/junit-security.xml i reports/security.html (pytest-html,
# jeden plik ze stylami); stare wyniki znikają przed przebiegiem. Test mutacyjny jest osobno: bash tests/security/mutation_check.sh.
test-security:
	@mkdir -p reports && rm -f reports/junit-security.xml reports/security.html
	KUBE_CONTEXT='$(KUBE_CONTEXT)' uv run --locked pytest -m security tests \
		--junitxml=reports/junit-security.xml --html=reports/security.html --self-contained-html

# Wszystkie testy na klastrze z make up (T27) w jednym przebiegu pytest i w tej kolejności: przepływ alertu
# (tests/e2e), obserwowalność (tests/observability) i bezpieczeństwo (tests/security). E2e idzie pierwsze, bo wymaga
# alertów orders bez niedawnej aktywności, a testy logów i bezpieczeństwa same wywołują PodRestarts, anomalie
# i PolicyDeniedConnections. Start po rozgrzewce detektora (aiops_model_ready = 1 dla obu usług), kolejny przebieg
# najwcześniej 30 min po końcu poprzedniego; inaczej testy e2e padają z godziną, po której można ponowić.
# Uruchamiaj na dedykowanym lokalnym klastrze kind; cel odrzuca KUBE_CONTEXT bez prefiksu kind-.
# Wyniki: reports/junit-test.xml (z opóźnieniami e-maili we właściwościach email_delay_seconds:<alert>)
# i reports/test.html; stare wyniki znikają przed przebiegiem.
test:
	@case '$(KUBE_CONTEXT)' in kind-*) ;; *) printf '%s\n' 'make test wymaga lokalnego klastra kind (KUBE_CONTEXT z prefiksem kind-).' >&2; exit 1 ;; esac
	@mkdir -p reports && rm -f reports/junit-test.xml reports/test.html
	KUBE_CONTEXT='$(KUBE_CONTEXT)' uv run --locked pytest tests/e2e tests/observability tests/security \
		--junitxml=reports/junit-test.xml --html=reports/test.html --self-contained-html

# Raport testów (T31, scripts/report.py): przebieg E2E (domyślnie najnowszy zielony na main; E2E_RUN=<id> wybiera
# inny) i przebiegi CI oraz Images z pushu jego commitu. Artefakty trafiają do reports/ci/ (usuwany przed pobraniem,
# tylko gdy ma znacznik .report-artifacts), raport z mapą kryteriów odbioru do reports/raport-testow.md. Wymaga gh
# zalogowanego do GitHuba (gh auth login), nie wymaga klastra. E2E_RUN trafia do skryptu przez środowisko (make
# eksportuje zmienne z wiersza poleceń), nie przez tekst polecenia. Kod skryptu 1: brak przebiegu E2E, błąd gh albo
# raport z problemami (plik powstaje mimo to); 2: zła wartość E2E_RUN. Make zgłasza wtedy błąd receptury (kod 2).
report:
	uv run --locked python scripts/report.py

# Stan platformy: węzły, release'y Helm i pody we wszystkich namespace'ach.
status:
	kubectl --context $(KUBE_CONTEXT) get nodes
	helm list --all-namespaces --kube-context $(KUBE_CONTEXT)
	kubectl --context $(KUBE_CONTEXT) get pods --all-namespaces

# Adresy z docs/architektura.md („Dostęp z hosta”); w nawiasie zadanie, które wdraża usługę.
urls:
	@echo "frontend      http://localhost:8080"
	@echo "Grafana       http://localhost:3000 (T16)"
	@echo "Mailpit UI    http://localhost:8025 (T19)"
	@echo "Hubble UI     make hubble-ui, potem http://localhost:12000"
	@echo "Hubble Relay  make hubble-relay, potem hubble observe (localhost:4245)"
	@echo "Prometheus    make prometheus, potem http://localhost:9090 (T16)"
	@echo "Alertmanager  make alertmanager, potem http://localhost:9093 (T16)"

# Hasło admina Grafany (T14) z Secretu grafana-admin w monitoring, który tworzy make secrets; użytkownik: admin.
# Wypisuje tylko hasło i znak nowego wiersza, więc nadaje się do podstawienia w powłoce. Bez Secretu: błąd kubectl (NotFound).
grafana-password:
	@kubectl --context $(KUBE_CONTEXT) -n monitoring get secret grafana-admin -o go-template='{{index .data "admin-password" | base64decode}}{{"\n"}}'

# Hubble UI w przeglądarce: port-forward na localhost:12000, Ctrl+C kończy.
hubble-ui:
	cilium hubble ui --context $(KUBE_CONTEXT)

# Hubble Relay dla CLI: port-forward na localhost:4245 (domyślny adres hubble), Ctrl+C kończy.
# W osobnym terminalu: hubble observe --last 20
hubble-relay:
	cilium hubble port-forward --context $(KUBE_CONTEXT)

# Prometheus (T16) na localhost:9090: port-forward, Ctrl+C kończy.
# Usługi prometheus-operated i alertmanager-operated tworzy prometheus-operator niezależnie od nazwy release'u.
prometheus:
	kubectl --context $(KUBE_CONTEXT) -n monitoring port-forward svc/prometheus-operated 9090:9090

# Alertmanager (T16) na localhost:9093: port-forward, Ctrl+C kończy.
alertmanager:
	kubectl --context $(KUBE_CONTEXT) -n monitoring port-forward svc/alertmanager-operated 9093:9093
