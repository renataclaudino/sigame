# SIGAME — FATEC Franca (Análise e Desenvolvimento de Sistemas)

Aplicativo web/PWA para a turma de **ADS da FATEC Franca ("Dr. Thomaz Novelino")**.

## Funcionalidades

- **Contas por aluno** com login (e-mail pessoal ou institucional + senha) e cadastro protegido por **código da turma**.
- **Disciplinas compartilhadas**: cada aluno puxa as matérias do seu semestre; quem está na mesma disciplina forma a "turma" dela.
- **Provas e atividades compartilhadas**: qualquer aluno matriculado na disciplina pode cadastrar datas, e todos os colegas daquela disciplina veem e recebem os alertas. Só quem cadastrou pode editar/excluir; "concluído" é individual. Datas duplicadas são bloqueadas.
- **Notas individuais**: B1/B2 com pesos, ponto por presença, pontos extras, campo de observações e cálculo de "quanto precisa tirar para média 6,0".
- **Presença por GPS** (individual) validada pelo raio da FATEC Franca.
- **Notificações** 3 dias antes e/ou resumo semanal, e exportação da agenda (.ics).

## Configuração

| Variável | Padrão | Descrição |
|---|---|---|
| `SIGAME_INVITE_CODE` | `ADS-FATEC-FRANCA` | Código que os alunos digitam para criar conta. **Troque em produção.** |
| `SIGAME_DB_PATH` | `sigame_turma.db` | Caminho do banco SQLite. |

## Executar localmente

```powershell
cd C:\Users\renat\Documents\SIGAME
$env:SIGAME_INVITE_CODE = "MEU-CODIGO"
.\run.ps1
```

Acesse `http://127.0.0.1:8000`.

## Testes

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

> GPS e notificações no celular exigem **HTTPS** (ex.: Caddy + Let's Encrypt no servidor).
