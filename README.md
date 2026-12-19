# Pipeline QA complet piloté par l'IA

**Projet de synthèse – Sujet 12 · ENIS, Génie Informatique 3 · 2026-2027**
Salma Bouarada et Mariem Hachicha

---

## 1. Le projet en une phrase

Une IA (Gemini) **écrit les cas de test** d'une application à partir de ses règles métier. Ensuite, notre pipeline **vérifie** ces cas, les **transforme en tests automatiques**, les **exécute** sur la vraie application et **analyse les résultats**. Tout cela se relance automatiquement à chaque modification du code.

> **La question du projet :** peut-on faire confiance à une IA pour tester une application ?
> **Notre réponse :** oui, à condition de contrôler et d'exécuter tout ce qu'elle produit.

---

## 2. L'application testée : PetClinic

PetClinic est une application de **gestion de clinique vétérinaire**. Elle gère les propriétaires, leurs animaux, les visites, les vétérinaires et les comptes utilisateurs.

Quatre profils l'utilisent, et **chacun a ses propres droits** :

| Profil | Ce qu'il peut faire |
|---|---|
| Administrateur | tout, y compris créer les comptes, les vétérinaires et les spécialités |
| Réceptionniste | enregistrer les propriétaires, leurs animaux et les visites |
| Vétérinaire | consulter les dossiers et enregistrer les visites |
| Propriétaire (client) | consulter **uniquement** sa fiche, ses animaux et leurs visites |

L'application est une **API REST** (Spring Boot), sécurisée par **jeton JWT**, et décrite par un **contrat OpenAPI** (`openapi.yml`).
Elle est issue du projet open source *spring-petclinic-rest*, que nous avons simplifié et adapté (voir la [section 9](#9-détails-techniques-sur-lapplication-testée)).

---

## 3. Le pipeline, étape par étape

```
 ┌──────────────┐   ┌──────────────┐   ┌──────────────┐   ┌──────────────┐
 │ 1. Exigences │──▶│ 2. Gemini    │──▶│ 3. Contrôle  │──▶│ 4. Kiwi TCMS │
 │ 90 règles    │   │ écrit les    │   │ 5 vérifica-  │   │ les cas sont │
 │ métier       │   │ cas de test  │   │ tions auto.  │   │ rangés/suivis│
 └──────────────┘   └──────────────┘   └──────────────┘   └──────┬───────┘
                                                                 │
 ┌──────────────┐   ┌──────────────┐   ┌──────────────┐          │
 │ 7. CI GitHub │◀──│ 6. Résultats │◀──│ 5. Tests Java│◀─────────┘
 │ Actions :    │   │ + couverture │   │ exécutés sur │
 │ vert / rouge │   │ (JaCoCo)     │   │ l'application│
 └──────────────┘   └──────────────┘   └──────────────┘
```

| Étape | Ce qui se passe | Outil | Fichiers |
|---|---|---|---|
| **1. Exigences** | Nous avons écrit 90 règles que l'application doit respecter, à partir de son contrat OpenAPI. Exemple : *« on ne peut pas ajouter une visite à un animal chez un propriétaire qui n'est pas le sien »*. | — | `requirements/requirements.json` |
| **2. Génération** | Pour chaque exigence, un script envoie un **prompt** à Gemini, qui répond avec 2 à 4 cas de test au format JSON. | Gemini, Python | `pipeline/generate_testcases.py`, `pipeline/prompts/testcases_v3.md` |
| **3. Contrôle** | Chaque cas est vérifié automatiquement avant d'être gardé (voir l'encadré ci-dessous). Un cas refusé est écarté, mais l'erreur est conservée. | Python, schéma JSON | `pipeline/testcase_schema.json`, `pipeline/recheck.py` |
| **4. Gestion** | Les cas sont envoyés dans Kiwi TCMS, chacun relié à son exigence. Après l'exécution, les résultats y sont renvoyés. | Kiwi TCMS (Docker) | `pipeline/export_kiwi.py`, `pipeline/report_kiwi.py` |
| **5. Tests** | Chaque cas JSON est transformé en test Java, puis exécuté sur la vraie application, qui démarre automatiquement. | JUnit 5, REST Assured, Maven | `pipeline/generate_java_tests.py` |
| **6. Analyse** | Les résultats sont comparés à la liste des échecs déjà analysés ; JaCoCo mesure la part du code exécutée. | JaCoCo | `testcases/expected_failures.txt`, `pipeline/check_results.py` |
| **7. CI** | GitHub Actions relance les étapes 3 à 6 à chaque envoi de code, sur une machine neuve. | GitHub Actions | `.github/workflows/qa-pipeline.yml` |

> **Les 5 contrôles appliqués à chaque cas écrit par l'IA**
> 1. **Le formulaire est complet** : le cas respecte le schéma JSON (titre, utilisateur, action, réponse attendue…).
> 2. **La bonne exigence** : le cas porte le numéro de l'exigence demandée.
> 3. **La bonne action** : la bonne méthode HTTP sur la bonne ressource.
> 4. **La bonne réponse attendue** : la même que celle de l'exigence.
> 5. **Pas de contradiction** : un cas « normal » attend un succès, un cas « erreur » une erreur, un cas « sécurité » un refus.

**Point important :** Gemini n'est appelé **qu'une seule fois** par exigence. Ses réponses brutes sont conservées (`testcases/testcases_v3/raw/`), avec le prompt exact envoyé (`sent/`). Tout le reste (contrôle, tests, analyse) peut être **rejoué à l'identique, sans rappeler l'IA**.

---

## 4. Un exemple complet : REQ-OWN-01

**L'exigence :** la création d'un propriétaire avec des champs valides réussit et renvoie le propriétaire créé, avec un identifiant attribué par le serveur. Réponse attendue : **201 (créé)**.

**Les 3 cas écrits par Gemini :**

| Cas | Idée | Qui | Données | Attendu |
|---|---|---|---|---|
| TC-OWN-01-01 | cas normal | réceptionniste | John Doe, Springfield | 201, un identifiant, le bon nom |
| TC-OWN-01-02 | autre utilisateur | administrateur | Alice Smith, Metropolis | 201, un identifiant, le bon nom |
| TC-OWN-01-03 | adresse longue | réceptionniste | Robert Johnson, Paris (Apt 4B) | 201, un identifiant, le bon nom |

**Le test Java généré automatiquement pour le premier cas :**

```java
void tc_own_01_01() {
    request("reception")
        .body("{\"firstName\":\"John\",\"lastName\":\"Doe\", ...}")
    .when().post("/api/owners")
    .then().statusCode(201)
        .body("id", notNullValue())
        .body("firstName", equalTo("John"))
        .body("lastName", equalTo("Doe"));
}
```

**Résultat :** les 3 tests réussissent.

---

## 5. Les résultats

### Génération par l'IA

| Mesure | Résultat |
|---|---|
| Exigences écrites | **90** (30 fonctionnement · 24 contrôle des données · 17 sécurité · 15 erreurs · 4 pagination) |
| Exigences envoyées à Gemini | **69 / 90** |
| Cas de test générés | **188** |
| Cas acceptés par les 5 contrôles | **188 / 188** |

### Amélioration du prompt (mêmes 10 exigences à chaque version)

| Version | Ce qui a été ajouté | Cas valides |
|---|---|---|
| v1 | rôle, contexte, modèle à remplir, exigence, règles d'écriture | 10 / 24 (**42 %**) |
| v2 | une section « périmètre » : tester uniquement l'exigence demandée | 18 / 26 (**69 %**) |
| v3 | des exemples exacts du format attendu | 27 / 27 (**100 %**) |

Le détail est dans `pipeline/prompts/JOURNAL.md`.

### Exécution des 188 tests

| Résultat | Nombre | Signification |
|---|---|---|
| ✅ Réussis | **139** | l'application fait ce que dit l'exigence |
| 🔴 Écarts connus de PetClinic | **37** | l'application et son contrat ne disent pas la même chose |
| 🟠 Écarts réels non documentés | **2** | un écart réel que l'exigence n'avait pas prévu |
| 🟣 Erreurs de Gemini | **10** | le cas de test lui-même est faux |

**Les 49 échecs sont tous analysés et expliqués** dans `testcases/expected_failures.txt`. Quelques exemples :

- **Un vrai bug :** on peut ajouter une visite à un animal chez le mauvais propriétaire ; l'application accepte (201) au lieu de refuser (404).
- **Des plantages :** une pagination invalide provoque une erreur serveur (500) au lieu d'un refus propre (400).
- **Une documentation fausse :** pour créer une spécialité ou un utilisateur, l'application répond 201, ce qui est correct, mais le contrat annonce 200. Ici, c'est le contrat qu'il faudrait corriger.
- **Des erreurs de Gemini :** une date dans un mauvais format, une information obligatoire oubliée, un champ inventé. Ces erreurs ne se voient **qu'à l'exécution** : le cas était « bien écrit », mais faux.

> **Ce que ça montre sur l'IA :** 100 % des cas sont bien formés, mais 10 sur 188 (**5,3 %**) sont faux sur le fond. *Bien écrit ne veut pas dire juste* : il faut toujours exécuter.

### Couverture du code (JaCoCo)

| Mesure | Résultat | Seuil du projet (`pom.xml`) |
|---|---|---|
| Lignes de code exécutées | **61 %** (640 / 1 049) | 85 % — non atteint |
| Branches (« si… sinon… ») | **39 %** (117 / 300) | 66 % — non atteint |

### Intégration continue

Le premier lancement de GitHub Actions est **vert, en 58 secondes**. La CI est verte quand les échecs sont **exactement** les 49 déjà analysés. Elle passe au rouge si un **nouvel** échec apparaît (régression) ou si un échec connu **réussit** (la liste doit être mise à jour).

Les mêmes résultats (188 tests, 139 réussis, 49 échoués) ont été obtenus sur nos deux PC (Java 17 et Java 21) et dans la CI.

---

## 6. Organisation du dépôt

```
.
├── requirements/requirements.json      Les 90 exigences
├── pipeline/
│   ├── prompts/                        Les 3 versions du prompt + JOURNAL.md
│   ├── testcase_schema.json            Le schéma JSON d'un cas de test
│   ├── generate_testcases.py           Appel à Gemini + 5 contrôles
│   ├── recheck.py                      Refait les 5 contrôles, sans rappeler Gemini
│   ├── generate_java_tests.py          Cas JSON → tests Java (JUnit 5 + REST Assured)
│   ├── export_kiwi.py                  Envoie les cas dans Kiwi TCMS
│   ├── report_kiwi.py                  Envoie les résultats des tests dans Kiwi TCMS
│   ├── check_results.py                Compare les échecs à la liste de référence
│   ├── coverage_summary.py             Résumé de la couverture JaCoCo
│   └── demo_dashboard.py               Page web de démonstration
├── testcases/
│   ├── testcases_v1/ v2/ v3/           Cas générés (+ raw/ : réponses brutes, sent/ : prompts envoyés)
│   ├── runs.jsonl                      Journal des générations (date, modèle, nombre de cas)
│   └── expected_failures.txt           Les 49 échecs analysés (groupes A, B, C)
├── src/test/java/.../api/
│   ├── ApiTestBase.java                Démarre l'application, gère la connexion, remet la base à zéro
│   └── generated/                      Tests générés (recréés à chaque fois, non versionnés)
├── .github/workflows/qa-pipeline.yml   La CI GitHub Actions
└── src/main/...                        L'application PetClinic
```

---

## 7. Reproduire les résultats (Windows, CMD)

**Prérequis :** Java 17 ou plus, Python 3.11 ou plus, et Docker Desktop pour Kiwi TCMS.
**Une clé Gemini n'est nécessaire que pour régénérer des cas.** Les cas déjà générés sont dans le dépôt, donc tout le reste fonctionne sans clé.

```cmd
:: 1. Installer les dépendances Python
pip install -r pipeline\requirements.txt

:: 2. Refaire les 5 contrôles sur les 188 cas (sans appeler Gemini)
python pipeline\recheck.py testcases_v3 --strict

:: 3. Transformer les cas en tests Java
python pipeline\generate_java_tests.py

:: 4. Exécuter les tests et mesurer la couverture
mvnw.cmd test "-Dtest=REQ_*_Test,ApiSmokeTest" -Dmaven.test.failure.ignore=true -Dsurefire.exitTimeout=180 jacoco:report

:: 5. Comparer les échecs à la référence, puis afficher la couverture
python pipeline\check_results.py
python pipeline\coverage_summary.py

:: 6. (optionnel) Ouvrir la page de démonstration
python pipeline\demo_dashboard.py
```

**Où regarder ensuite :**
- rapports de tests : `target\surefire-reports\`
- rapport de couverture : `target\site\jacoco\index.html`
- page de démonstration : `target\demo\index.html`, avec un parcours animé d'une exigence à travers tout le pipeline

> Dans PowerShell, écrire `.\mvnw` au lieu de `mvnw.cmd`.

---

## 8. Limites et suite du travail

**Limites constatées :**
- **L'IA se trompe parfois** (10 cas sur 188). C'est pourquoi chaque cas est exécuté et chaque échec analysé.
- **Une seule génération par exigence :** la stabilité des réponses de Gemini (s'il répond pareil quand on redemande) n'a pas été mesurée.
- **Quota gratuit limité** à 20 demandes par jour ; les demandes qui échouent (serveurs surchargés) comptent aussi.
- **Couverture sous les seuils** du projet (61 % / 39 % contre 85 % / 66 %).

**Suite prévue :**
- générer les **21 exigences restantes** (vétérinaires, spécialités, types d'animaux, visites, erreurs) et écrire à la main 3 tests de sécurité ;
- ajouter des tests sur les cas d'erreur pour **augmenter la couverture** ;
- une **version 4 du prompt** pour éviter les erreurs observées (format des dates, champs obligatoires).

---

## 9. Détails techniques sur l'application testée

Base : [spring-petclinic-rest](https://github.com/spring-petclinic/spring-petclinic-rest), commit `5180cc9bd0163393c4e628bedc1bc4c27cfaab1b`, licence Apache 2.0 (voir `LICENSE.txt`).

### Principales modifications

| Modification | Raison |
|---|---|
| Authentification par **jeton JWT** (`POST /api/auth/login`) au lieu de HTTP Basic | Une connexion plus réaliste |
| **4 rôles** métier : `ADMIN`, `RECEPTIONIST`, `VET`, `OWNER` | Correspondent aux métiers d'une clinique |
| Un client (`OWNER`) ne voit que ses propres données (classe `AccessChecker`) | Règle de confidentialité à tester |
| Erreurs 401 et 403 renvoyées explicitement | Avant, elles devenaient des erreurs 500 |
| Mot de passe haché (BCrypt) à la création d'un utilisateur | Correction d'un bug : l'utilisateur créé ne pouvait pas se connecter |
| Suppression du code inutilisé (couches JDBC/JPA alternatives, utilitaires, configurations MySQL/HSQLDB) | Simplifier l'application testée |
| Suppression des tests et de la CI d'origine | Ils sont remplacés par notre pipeline |

### Utilisateurs de démonstration (mot de passe = nom d'utilisateur)

| Utilisateur | Rôle | Fiche propriétaire liée |
|---|---|---|
| `admin` | `ROLE_ADMIN` | — |
| `reception` | `ROLE_RECEPTIONIST` | — |
| `vet` | `ROLE_VET` | — |
| `george` | `ROLE_OWNER` | propriétaire n°1 (George Franklin) |
| `betty` | `ROLE_OWNER` | propriétaire n°2 (Betty Davis) |

### Lancer l'application seule (pour explorer l'API)

```cmd
docker compose up -d
mvnw.cmd spring-boot:run
```

- API : `http://localhost:9966/petclinic/api/...`
- Swagger UI : `http://localhost:9966/petclinic/swagger-ui.html`. Appeler `/api/auth/login`, copier `accessToken`, cliquer sur **Authorize** et le coller.

L'application utilise **PostgreSQL** (port **5433**, via Docker). Les tests utilisent une base **H2 en mémoire**, remise à zéro avant chaque test, sans Docker.
