// Global functions
function sendSuggestedMessage(message) {
  if (window.chatbot) {
    window.chatbot.sendMessage(message);
  }
}

function exportSelected(format) {
  if (window.chatbot) {
    window.chatbot.exportMessages(format);
  }
}

function toggleTTS() {
  if (window.chatbot) {
    window.chatbot.ttsEnabled = !window.chatbot.ttsEnabled;
    const toggle = document.getElementById("ttsToggle");

    if (window.chatbot.ttsEnabled) {
      toggle.classList.add("active");
      toggle.textContent = "🔊 Voice Response";
    } else {
      toggle.classList.remove("active");
      toggle.textContent = "🔇 Voice Disabled";
    }
  }
}

function toggleMemory() {
  if (window.chatbot) {
    window.chatbot.memoryEnabled = !window.chatbot.memoryEnabled;
    const toggle = document.getElementById("memoryToggle");

    if (window.chatbot.memoryEnabled) {
      toggle.classList.add("active");
      toggle.textContent = "🧠 Use Memory";
    } else {
      toggle.classList.remove("active");
      toggle.textContent = "🧠 Memory Off";
    }
  }
}

function toggleTTSControls() {
  const ttsControls = document.getElementById("ttsControls");
  const toggleButton = document.getElementById("ttsControlsToggle");

  if (ttsControls.classList.contains("show")) {
    ttsControls.classList.remove("show");
    toggleButton.classList.remove("active");
    toggleButton.textContent = "⚙️ Voice Settings";
  } else {
    ttsControls.classList.add("show");
    toggleButton.classList.add("active");
    toggleButton.textContent = "⚙️ Hide Settings";
  }
}

function showKnowledgeSearch() {
  const query = prompt("Search travel knowledge base:");
  if (query) {
    fetch(`/api/knowledge/search?query=${encodeURIComponent(query)}`)
      .then((response) => response.json())
      .then((data) => {
        let message = `Knowledge search results for "${query}":\n\n`;
        if (data.results.length > 0) {
          data.results.forEach((result, index) => {
            message += `${index + 1}. **${result.title}** (${result.category})\n`;
            message += `   ${result.content}\n\n`;
          });
        } else {
          message += "No results found.";
        }

        if (window.chatbot) {
          window.chatbot.addMessage(message, "bot");
        }
      })
      .catch((error) => {
        console.error("Knowledge search error:", error);
        alert("Failed to search knowledge base.");
      });
  }
}

// Initialize chatbot when page loads
document.addEventListener("DOMContentLoaded", () => {
  // Trigger service warmup for faster first chat (non-blocking)
  fetch('/api/warmup').then(r => r.json()).then(data => {
    console.log('🔥 Services warming up in background:', data.message);
  }).catch(e => console.log('Warmup initiated (non-critical)'));
  
  // Check if markdown libraries are loaded
  const checkLibraries = () => {
    const markedLoaded = typeof marked !== 'undefined';
    const purifyLoaded = typeof DOMPurify !== 'undefined';
    const hljsLoaded = typeof hljs !== 'undefined';
    
    if (markedLoaded && purifyLoaded) {
      console.log('✅ Core markdown libraries loaded successfully');
      if (hljsLoaded) {
        console.log('✅ Syntax highlighting library loaded');
      } else {
        console.log('⚠️ Syntax highlighting not available');
      }
      window.chatbot = new TravelChatbot();
    } else {
      const missing = [];
      if (!markedLoaded) missing.push('Marked.js');
      if (!purifyLoaded) missing.push('DOMPurify');
      console.log(`⏳ Waiting for libraries: ${missing.join(', ')}`);
      setTimeout(checkLibraries, 100);
    }
  };
  
  checkLibraries();
});