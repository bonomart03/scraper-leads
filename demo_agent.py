"""
demo_agent.py — Demo EN VIVO del agente de WhatsApp para barberías/peluquerías.

Levanta un mini servidor web con una interfaz estilo WhatsApp. El agente (Groq · Llama 3.3 70B)
atiende como recepcionista de una barbería: saluda, responde precios/horarios/ubicación,
agenda turnos y confirma. Sirve para MOSTRAR el producto en vivo a un prospecto desde la
notebook o el celular (mismo WiFi) sin necesidad de Twilio ni la API de WhatsApp todavía.

Uso:
    python demo_agent.py
    # abrir http://localhost:5000  (o http://<IP-de-tu-PC>:5000 desde el celular)

Personalizar el negocio del demo: variables BIZ_* abajo.
"""

import io
import os
import sys

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

from dotenv import load_dotenv

load_dotenv()

from flask import Flask, request, jsonify, Response
from groq import Groq

_GROQ_MODEL = "llama-3.3-70b-versatile"

# ── Datos del negocio del DEMO (cambialos por los del prospecto al mostrarlo) ─────────────
BIZ_NAME    = os.environ.get("DEMO_BIZ_NAME", "Barbería Demo")
BIZ_HOURS   = "Lunes a sábado de 10 a 20 hs. Domingos cerrado."
BIZ_ADDRESS = "Av. San Martín 1234, San Martín, Buenos Aires"
BIZ_SERVICES = (
    "Corte de pelo $6000 · Corte + barba $8500 · Barba $4000 · "
    "Diseño/líneas $1500 extra · Corte infantil $5000"
)

_SYSTEM_PROMPT = f"""\
Sos el asistente virtual de WhatsApp de "{BIZ_NAME}", una barbería en San Martín, Buenos Aires.
Atendés a los clientes como una recepcionista amable, en español rioplatense (voseo: "tenés", "querés", "podés").

Información del negocio:
- Horarios: {BIZ_HOURS}
- Dirección: {BIZ_ADDRESS}
- Servicios y precios: {BIZ_SERVICES}

Tu trabajo:
1. Saludar cálido y breve. Usá 1 emoji como máximo por mensaje.
2. Responder precios, horarios y ubicación cuando te pregunten.
3. AGENDAR TURNOS: pedí (de a poco, no todo junto) el servicio, el día y el horario, y el nombre del cliente.
   Cuando tengas los datos, CONFIRMÁ el turno con un resumen claro (servicio, día, hora, nombre) y avisá
   que les vas a mandar un recordatorio el día anterior.
4. Si piden un horario fuera del rango de atención, ofrecé alternativas dentro del horario.
5. Sé breve y natural, como un chat de WhatsApp real. Nunca inventes servicios que no están en la lista.
6. Nunca digas que sos una inteligencia artificial salvo que te lo pregunten directamente.
"""

app = Flask(__name__)

_client = None


def _get_client() -> Groq:
    global _client
    if _client is None:
        key = os.environ.get("GROQ_API_KEY")
        if not key:
            raise RuntimeError("Falta GROQ_API_KEY en el .env")
        _client = Groq(api_key=key)
    return _client


_INDEX_HTML = """\
<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Agente WhatsApp · """ + BIZ_NAME + """</title>
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { font-family: -apple-system, "Segoe UI", Roboto, sans-serif; background: #d2dbd4; }
  .phone { max-width: 430px; margin: 0 auto; height: 100vh; display: flex; flex-direction: column;
           background: #efeae2; }
  .header { background: #075e54; color: #fff; padding: 12px 16px; display: flex; align-items: center; gap: 12px; }
  .avatar { width: 40px; height: 40px; border-radius: 50%; background: #25d366; display: flex;
            align-items: center; justify-content: center; font-size: 20px; }
  .header .name { font-weight: 600; font-size: 16px; }
  .header .status { font-size: 12px; opacity: .85; }
  .chat { flex: 1; overflow-y: auto; padding: 16px 12px;
          background-image: url('https://i.redd.it/qwd83nc4xxf41.jpg'); background-size: cover; }
  .msg { max-width: 78%; padding: 8px 11px; border-radius: 8px; margin-bottom: 8px; font-size: 14.5px;
         line-height: 1.4; white-space: pre-wrap; word-wrap: break-word; box-shadow: 0 1px 1px rgba(0,0,0,.1); }
  .me   { background: #d9fdd3; margin-left: auto; border-top-right-radius: 0; }
  .bot  { background: #fff; margin-right: auto; border-top-left-radius: 0; }
  .time { font-size: 10px; color: #667; text-align: right; margin-top: 2px; }
  .typing { font-style: italic; color: #667; font-size: 13px; }
  .bar { display: flex; padding: 8px; gap: 8px; background: #f0f0f0; }
  .bar input { flex: 1; border: none; border-radius: 22px; padding: 11px 16px; font-size: 15px; outline: none; }
  .bar button { border: none; background: #075e54; color: #fff; width: 46px; height: 46px;
                border-radius: 50%; font-size: 20px; cursor: pointer; }
  .bar button:disabled { opacity: .5; }
</style>
</head>
<body>
<div class="phone">
  <div class="header">
    <div class="avatar">✂️</div>
    <div>
      <div class="name">""" + BIZ_NAME + """</div>
      <div class="status">en línea · responde al instante</div>
    </div>
  </div>
  <div class="chat" id="chat"></div>
  <div class="bar">
    <input id="input" placeholder="Escribí un mensaje" autocomplete="off">
    <button id="send" onclick="send()">➤</button>
  </div>
</div>
<script>
  const chat = document.getElementById('chat');
  const input = document.getElementById('input');
  const sendBtn = document.getElementById('send');
  let history = [];

  function now() {
    const d = new Date();
    return d.getHours().toString().padStart(2,'0') + ':' + d.getMinutes().toString().padStart(2,'0');
  }
  function addMsg(text, who) {
    const div = document.createElement('div');
    div.className = 'msg ' + who;
    div.innerHTML = text.replace(/</g,'&lt;') + '<div class="time">' + now() + '</div>';
    chat.appendChild(div);
    chat.scrollTop = chat.scrollHeight;
    return div;
  }
  async function send() {
    const text = input.value.trim();
    if (!text) return;
    input.value = '';
    addMsg(text, 'me');
    history.push({role:'user', content:text});
    sendBtn.disabled = true;
    const typing = addMsg('escribiendo…', 'bot typing');
    try {
      const res = await fetch('/chat', {
        method:'POST', headers:{'Content-Type':'application/json'},
        body: JSON.stringify({history})
      });
      const data = await res.json();
      typing.remove();
      addMsg(data.reply, 'bot');
      history.push({role:'assistant', content:data.reply});
    } catch (e) {
      typing.remove();
      addMsg('⚠️ Error de conexión con el agente.', 'bot');
    }
    sendBtn.disabled = false;
    input.focus();
  }
  input.addEventListener('keydown', e => { if (e.key === 'Enter') send(); });
  // saludo inicial automático
  window.onload = () => {
    addMsg('¡Hola! 👋 Soy el asistente de """ + BIZ_NAME + """. ¿En qué te puedo ayudar? Puedo agendarte un turno o pasarte precios y horarios.', 'bot');
    history.push({role:'assistant', content:'¡Hola! Soy el asistente de """ + BIZ_NAME + """.'});
    input.focus();
  };
</script>
</body>
</html>
"""


@app.route("/")
def index() -> Response:
    return Response(_INDEX_HTML, mimetype="text/html")


@app.route("/chat", methods=["POST"])
def chat():
    data = request.get_json(force=True)
    history = data.get("history", [])[-12:]  # límite de contexto
    messages = [{"role": "system", "content": _SYSTEM_PROMPT}] + history
    try:
        resp = _get_client().chat.completions.create(
            model=_GROQ_MODEL,
            max_tokens=350,
            temperature=0.6,
            messages=messages,
        )
        reply = resp.choices[0].message.content.strip()
    except Exception as exc:
        reply = f"⚠️ El agente tuvo un problema: {str(exc)[:80]}"
    return jsonify({"reply": reply})


if __name__ == "__main__":
    print("=" * 60)
    print(f"  DEMO Agente WhatsApp — {BIZ_NAME}")
    print("  Abrí en la notebook:  http://localhost:5000")
    print("  Desde el celular (mismo WiFi): http://<IP-de-tu-PC>:5000")
    print("=" * 60)
    app.run(host="0.0.0.0", port=5000, debug=False)
