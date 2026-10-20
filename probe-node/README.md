# Radar probe node

Druhý měřicí bod. Běží na jiném počítači (starý notebook, Raspberry Pi) ve stejné
Wi-Fi jako Radar, pinguje zařízení a posílá jen odezvu, kolísání a ztrátu.
Nečte provoz ani sílu signálu. Postup pokusu je v `docs/ROADMAP.md` (Fáze 3).

1. V Radaru (přihlášený admin, důvěryhodná síť) zaregistruj uzel:
   `POST /api/v1/probe-nodes` s `{"schema_version":"1.0","name":"Pokoj"}`.
   Odpověď ukáže `key` a `source_key` **jen jednou**.
2. Na uzlu (Python 3.9+, bez balíčků):

```bash
python node.py --server http://192.168.1.10:8000 --key KLIC --source-key node-xxxxxxxx
```

Uzel patří k síti, na které byl zaregistrován. Na jiné síti ho Radar odmítne.
