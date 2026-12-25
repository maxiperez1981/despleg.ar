(() => {
  const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  const form = document.getElementById("voiceForm");
  if (!form) return;
  const textarea = form.querySelector("textarea");
  const button = document.getElementById("voiceButton");
  const status = document.getElementById("voiceStatus");

  if (!SpeechRecognition) {
    if (status) status.textContent = "Este navegador no permite dictado por voz. Probá con Chrome o Edge.";
    if (button) button.disabled = true;
    return;
  }

  const recognition = new SpeechRecognition();
  recognition.lang = "es-AR";
  recognition.interimResults = true;
  recognition.continuous = true;
  let listening = false;
  let baseText = "";

  function setListening(value) {
    listening = value;
    button.classList.toggle("listening", value);
    button.textContent = value ? "Escuchando..." : "Hablar";
    if (status) status.textContent = value ? "Te escucho. Cuando termines, tocá de nuevo y después Enviar." : "Podés dictar y revisar antes de enviar.";
  }

  button.addEventListener("click", () => {
    if (listening) {
      recognition.stop();
      setListening(false);
      return;
    }
    baseText = textarea.value.trim();
    try {
      recognition.start();
      setListening(true);
    } catch (err) {
      if (status) status.textContent = "No pude abrir el micrófono. Revisá permisos del navegador.";
    }
  });

  recognition.addEventListener("result", (event) => {
    let finalText = "";
    let interimText = "";
    for (let i = event.resultIndex; i < event.results.length; i += 1) {
      const chunk = event.results[i][0].transcript;
      if (event.results[i].isFinal) finalText += chunk;
      else interimText += chunk;
    }
    const parts = [baseText, finalText || interimText].filter(Boolean);
    textarea.value = parts.join(baseText ? " " : "");
  });

  recognition.addEventListener("end", () => setListening(false));
  recognition.addEventListener("error", () => {
    setListening(false);
    if (status) status.textContent = "No pude escuchar bien. Probá de nuevo o revisá permisos.";
  });

  if ("speechSynthesis" in window) {
    document.querySelectorAll(".ai-bubble").forEach((bubble) => {
      const text = bubble.querySelector("p")?.innerText?.trim();
      if (!text) return;
      const speak = document.createElement("button");
      speak.type = "button";
      speak.className = "speak-reply";
      speak.textContent = "Escuchar respuesta";
      speak.addEventListener("click", () => {
        window.speechSynthesis.cancel();
        const utterance = new SpeechSynthesisUtterance(text);
        utterance.lang = "es-AR";
        window.speechSynthesis.speak(utterance);
      });
      bubble.appendChild(speak);
    });
  }
})();
