// إضافة رسالة لواجهة الشات
function addMessage(sender, text) {
  const box = document.getElementById("chat-messages");
  const div = document.createElement("div");

  div.style.margin = "6px 0";
  div.style.maxWidth = "85%";
  div.style.padding = "8px 12px";
  div.style.borderRadius = "10px";
  div.style.fontSize = "14px";
  div.style.wordWrap = "break-word";

  if (sender === "Vous") {
    // رسالة المستخدم
    div.style.alignSelf = "flex-end";
    div.style.backgroundColor = "#3498db";
    div.style.color = "#fff";
  } else {
    // رسالة البوت
    div.style.alignSelf = "flex-start";
    div.style.backgroundColor = "#ecf0f1";
    div.style.color = "#2c3e50";
  }

  div.textContent = sender + " : " + text;
  box.appendChild(div);
  box.scrollTop = box.scrollHeight;
}

// Vérification de la compatibilité de l'API Web Speech
const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
const SpeechSynthesis = window.speechSynthesis;

// Fonction pour la reconnaissance vocale
function startVoiceInput() {
  if (!SpeechRecognition) {
    alert("Votre navigateur ne supporte pas la reconnaissance vocale.");
    return;
  }

  const recognition = new SpeechRecognition();
  recognition.lang = 'fr-FR'; // Langue française
  recognition.interimResults = false;
  recognition.maxAlternatives = 1;

  recognition.onstart = function() {
    document.getElementById("voice-input-btn").textContent = "🎙️";
  };

  recognition.onresult = function(event) {
    const transcript = event.results[0][0].transcript;
    document.getElementById("chat-input").value = transcript;
    sendChatMessage(); // Envoyer automatiquement après la reconnaissance
  };

  recognition.onerror = function(event) {
    console.error("Erreur de reconnaissance vocale:", event.error);
    addMessage("Bot", "Erreur lors de la reconnaissance vocale.");
  };

  recognition.onend = function() {
    document.getElementById("voice-input-btn").textContent = "🎤";
  };

  recognition.start();
}

// Fonction pour la synthèse vocale
function speakText(text) {
  if (!SpeechSynthesis) {
    alert("Votre navigateur ne supporte pas la synthèse vocale.");
    return;
  }

  const utterance = new SpeechSynthesisUtterance(text);
  utterance.lang = 'fr-FR'; // Langue française

  speechSynthesis.speak(utterance);
}

// إرسال الرسالة إلى السيرفر Flask (route /chat)
function sendChatMessage() {
  const input = document.getElementById("chat-input");
  const message = input.value.trim();
  if (!message) return;

  // عرض رسالة المستخدم
  addMessage("Vous", message);
  input.value = "";

    fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body: "message=" + encodeURIComponent(message)
    })
      .then(res => res.json())
      .then(data => {
        // جواب البوت (TF-IDF من Python)
        addMessage("Bot", data.response);
      })
      .catch(err => {
        console.error(err);
        addMessage("Bot", "errur de connexions.");
      });
  }
}

// دع
document.addEventListener("DOMContentLoaded", () => {
  const input = document.getElementById("chat-input");
  if (input) {
    input.addEventListener("keydown", e => {
      if (e.key === "Enter") {
        sendChatMessage();
      }
    });
  }

  // Gestionnaire pour le bouton d'entrée vocale
  const voiceInputBtn = document.getElementById("voice-input-btn");
  if (voiceInputBtn) {
    voiceInputBtn.addEventListener("click", startVoiceInput);
  }

  // Gestionnaire pour le bouton de sortie vocale
  const voiceOutputBtn = document.getElementById("voice-output-btn");
  if (voiceOutputBtn) {
    voiceOutputBtn.addEventListener("click", () => {
      const lastBotMessage = document.querySelector("#chat-messages div:last-child");
      if (lastBotMessage && lastBotMessage.textContent.startsWith("Bot : ")) {
        const text = lastBotMessage.textContent.replace("Bot : ", "");
        speakText(text);
      }
    });
  }

  // رسالة ترحيب أولى
  if (document.getElementById("chat-messages")) {
    addMessage("Bot", "banjour ! comment puis-je vous aider?");
  }
});
