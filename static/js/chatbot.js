class TravelChatbot {
  constructor() {
    this.userId = this.generateOrRetrieveUserId(); // Generate unique user ID
    this.conversationId = this.generateConversationId();
    this.socket = null;
    this.isConnected = false;
    this.isReturningUser = false; // Will be set by generateOrRetrieveUserId
    this.messages = []; // Store all messages for export
    this.ttsEnabled = true;
    this.memoryEnabled = true;
    this.currentAudio = null;
    this.speechSpeed = 1.0; // Default speech speed
    this.selectedVoice = "alloy"; // Default voice
    this.selectedModel = "tts-1"; // Default TTS model

    this.initializeElements();
    this.setupEventListeners();
    this.connectWebSocket();
    this.checkSystemCapabilities();
    this.displayUserInfo();
  }

  generateOrRetrieveUserId() {
    // Check if user ID exists in localStorage
    let storedUserId = localStorage.getItem('travelbot_user_id');
    
    if (storedUserId) {
      console.log('Found existing user ID:', storedUserId);
      this.isReturningUser = true;
      return storedUserId;
    }

    // Generate new unique user ID based on browser fingerprint
    const fingerprint = this.generateBrowserFingerprint();
    const timestamp = Date.now();
    const userId = `user_${fingerprint}_${timestamp}`;
    
    // Store in localStorage for persistence
    localStorage.setItem('travelbot_user_id', userId);
    console.log('Generated new user ID:', userId);
    this.isReturningUser = false;
    
    return userId;
  }

  generateBrowserFingerprint() {
    // Create a simple browser fingerprint based on available properties
    const canvas = document.createElement('canvas');
    const ctx = canvas.getContext('2d');
    ctx.textBaseline = 'top';
    ctx.font = '14px Arial';
    ctx.fillText('Browser fingerprint', 2, 2);
    
    const fingerprint = [
      navigator.userAgent,
      navigator.language,
      screen.width + 'x' + screen.height,
      screen.colorDepth,
      new Date().getTimezoneOffset(),
      canvas.toDataURL()
    ].join('|');
    
    // Simple hash function
    let hash = 0;
    for (let i = 0; i < fingerprint.length; i++) {
      const char = fingerprint.charCodeAt(i);
      hash = ((hash << 5) - hash) + char;
      hash = hash & hash; // Convert to 32-bit integer
    }
    
    return Math.abs(hash).toString(36).substr(0, 8);
  }

  generateConversationId() {
    return "conv_" + Math.random().toString(36).substr(2, 9) + "_" + Date.now();
  }

  displayUserInfo() {
    // Add user info display to welcome message
    const welcomeMessage = document.querySelector('.welcome-message');
    if (welcomeMessage) {
      const isReturningUser = localStorage.getItem('travelbot_user_id') !== null;
      const storedName = localStorage.getItem('travelbot_user_name');
      
      // Update header if name exists
      if (storedName) {
        this.updateUserHeader(storedName);
      }
      
      const userInfoDiv = document.createElement('div');
      userInfoDiv.style.cssText = `
        margin-top: 15px;
        padding: 15px;
        background: rgba(255, 255, 255, 0.1);
        border-radius: 8px;
        font-size: 14px;
        color: rgba(255, 255, 255, 0.9);
        border-left: 4px solid rgba(255, 255, 255, 0.3);
      `;
      
      let userInfoContent = '';
      
      if (isReturningUser && storedName) {
        userInfoContent = `
          <div style="display: flex; align-items: center; gap: 8px; margin-bottom: 8px;">
            <span style="font-size: 18px;">🎉</span>
            <strong>Welcome back, ${storedName}!</strong>
          </div>
          <div style="font-size: 12px; opacity: 0.8;">
            👤 User ID: ${this.userId}<br>
            💾 Your conversations and preferences have been restored
          </div>
        `;
      } else if (isReturningUser) {
        userInfoContent = `
          <div style="display: flex; align-items: center; gap: 8px; margin-bottom: 8px;">
            <span style="font-size: 18px;">🔄</span>
            <strong>Welcome back!</strong>
          </div>
          <div style="font-size: 12px; opacity: 0.8;">
            👤 User ID: ${this.userId}<br>
            💾 Your conversations have been restored
          </div>
          <div style="margin-top: 10px;">
            <button onclick="window.chatbot.showNameInput()" style="
              background: rgba(255, 255, 255, 0.2);
              border: 1px solid rgba(255, 255, 255, 0.3);
              color: white;
              padding: 6px 12px;
              border-radius: 15px;
              cursor: pointer;
              font-size: 12px;
              transition: all 0.3s ease;
            ">✏️ Set Your Name</button>
          </div>
        `;
      } else {
        userInfoContent = `
          <div style="display: flex; align-items: center; gap: 8px; margin-bottom: 8px;">
            <span style="font-size: 18px;">👋</span>
            <strong>Welcome to TravelBot Agent!</strong>
          </div>
          <div style="font-size: 12px; opacity: 0.8;">
            👤 Your new User ID: ${this.userId}<br>
            💾 Your conversations will be automatically saved
          </div>
          <div style="margin-top: 10px;">
            <button onclick="window.chatbot.showNameInput()" style="
              background: rgba(255, 255, 255, 0.2);
              border: 1px solid rgba(255, 255, 255, 0.3);
              color: white;
              padding: 6px 12px;
              border-radius: 15px;
              cursor: pointer;
              font-size: 12px;
              transition: all 0.3s ease;
            ">✏️ Set Your Name</button>
          </div>
        `;
      }
      
      userInfoDiv.innerHTML = userInfoContent;
      welcomeMessage.appendChild(userInfoDiv);
    }
  }

  showNameInput() {
    const currentName = localStorage.getItem('travelbot_user_name') || '';
    const name = prompt('What would you like me to call you?', currentName);
    
    if (name && name.trim()) {
      const trimmedName = name.trim();
      localStorage.setItem('travelbot_user_name', trimmedName);
      
      // Update header display
      this.updateUserHeader(trimmedName);
      
      // Refresh the user info display
      const welcomeMessage = document.querySelector('.welcome-message');
      const userInfoDiv = welcomeMessage.querySelector('div[style*="border-left"]');
      if (userInfoDiv) {
        userInfoDiv.remove();
      }
      this.displayUserInfo();
      
      // Add a message about the name being set
      this.addMessage(`Hello ${trimmedName}! 👋 I've saved your name and will remember it for future visits. How can I help you plan your travels today?`, 'bot');
    }
  }

  updateUserHeader(name) {
    const userHeader = document.getElementById('userHeader');
    const userDisplayName = document.getElementById('userDisplayName');
    
    if (name) {
      userDisplayName.textContent = name;
      userHeader.style.display = 'block';
    } else {
      userHeader.style.display = 'none';
    }
  }

  clearChat() {
    const welcomeMessage = this.chatMessages.querySelector(".welcome-message");
    this.chatMessages.innerHTML = "";
    if (welcomeMessage) {
      this.chatMessages.appendChild(welcomeMessage);
    }
    this.messages = [];
  }

  initializeElements() {
    this.chatMessages = document.getElementById("chatMessages");
    this.messageInput = document.getElementById("messageInput");
    this.chatForm = document.getElementById("chatForm");
    this.sendButton = document.getElementById("sendButton");
    this.typingIndicator = document.getElementById("typingIndicator");
    this.connectionStatus = document.getElementById("connectionStatus");
    this.exportControls = document.getElementById("exportControls");
    this.selectedCount = document.getElementById("selectedCount");
    this.ttsToggle = document.getElementById("ttsToggle");
    this.memoryToggle = document.getElementById("memoryToggle");
    this.memoryIndicator = document.getElementsByClassName("memory-indicator")[0];
    this.speedSlider = document.getElementById("speedSlider");
    this.speedValue = document.getElementById("speedValue");
    this.voiceSelect = document.getElementById("voiceSelect");
    this.modelSelect = document.getElementById("modelSelect");
  }

  setupEventListeners() {
    this.chatForm.addEventListener("submit", (e) => this.handleSubmit(e));

    // Auto-resize textarea
    this.messageInput.addEventListener("input", () => {
      this.messageInput.style.height = "auto";
      this.messageInput.style.height = Math.min(this.messageInput.scrollHeight, 120) + "px";
    });

    // Enter to send, Shift+Enter for new line
    this.messageInput.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        this.chatForm.dispatchEvent(new Event("submit"));
      }
    });

    // Speed slider event listener
    this.speedSlider.addEventListener("input", (e) => {
      this.speechSpeed = parseFloat(e.target.value);
      this.speedValue.textContent = this.speechSpeed.toFixed(1) + "x";
    });

    // Voice selection event listeners
    this.voiceSelect.addEventListener("change", (e) => {
      this.selectedVoice = e.target.value;
      console.log("Voice changed to:", this.selectedVoice);
    });

    this.modelSelect.addEventListener("change", (e) => {
      this.selectedModel = e.target.value;
      console.log("TTS model changed to:", this.selectedModel);
    });
  }

  async checkSystemCapabilities() {
    try {
      const response = await fetch("/api/stats");
      const data = await response.json();

      // Update TTS status
      if (!data.tts_available) {
        this.ttsEnabled = false;
        this.ttsToggle.classList.remove("active");
        this.ttsToggle.textContent = "🔇 Voice Disabled";
      }

      // Update memory status
      if (data.knowledge_base_entries > 0) {
        this.memoryIndicator.classList.add("active");
      } else {
        this.memoryIndicator.classList.remove("active");
      }

      console.log("System capabilities:", data);
    } catch (error) {
      console.error("Error checking capabilities:", error);
    }
  }

  connectWebSocket() {
    const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    const wsUrl = `${protocol}//${window.location.host}/ws/${this.userId}/${this.conversationId}`;

    this.socket = new WebSocket(wsUrl);

    this.socket.onopen = () => {
      this.isConnected = true;
      this.updateConnectionStatus(true);
      console.log("🔗 Connected to TravelBot Agent");
    };

    this.socket.onmessage = (event) => {
      const data = JSON.parse(event.data);
      this.handleBotResponse(data);
    };

    this.socket.onclose = () => {
      this.isConnected = false;
      this.updateConnectionStatus(false);
      console.log("🔌 Disconnected from TravelBot Agent");

      // Attempt to reconnect after 3 seconds
      setTimeout(() => this.connectWebSocket(), 3000);
    };

    this.socket.onerror = (error) => {
      console.error("❌ WebSocket error:", error);
      this.isConnected = false;
      this.updateConnectionStatus(false);
    };
  }

  disconnectWebSocket() {
    if (this.socket) {
      this.socket.close();
      this.socket = null;
      this.isConnected = false;
      this.updateConnectionStatus(false);
    }
  }

  updateConnectionStatus(connected) {
    if (connected) {
      this.connectionStatus.textContent = "🟢 Connected";
      this.connectionStatus.className = "connection-status connected";
    } else {
      this.connectionStatus.textContent = "🔴 Disconnected";
      this.connectionStatus.className = "connection-status disconnected";
    }
  }

  handleSubmit(e) {
    e.preventDefault();

    const message = this.messageInput.value.trim();
    if (!message || !this.isConnected) return;

    this.sendMessage(message);
    this.messageInput.value = "";
    this.messageInput.style.height = "auto";
  }

  sendMessage(message) {
    // Display user message
    this.addMessage(message, "user");

    // Show typing indicator
    this.showTypingIndicator();

    // Disable send button
    this.sendButton.disabled = true;

    // Send message via WebSocket
    if (this.socket && this.isConnected) {
      this.socket.send(
        JSON.stringify({
          message: message,
          user_id: this.userId,
          conversation_id: this.conversationId,
          speech_speed: this.speechSpeed,
          voice: this.selectedVoice,
          tts_model: this.selectedModel,
        })
      );
    }
  }

  handleBotResponse(data) {
    if (data.type === "tool_start") {
      // Show which tool is being called while the user waits
      this.updateTypingIndicator(`🔧 Using ${data.tool.replace(/_/g, " ")}…`);
      return;
    }

    if (data.type === "chunk") {
      // First chunk — swap typing indicator for a live message bubble
      if (!this._streamingEl) {
        this.hideTypingIndicator();
        this._streamingEl = this._createStreamingBubble();
        this._streamingText = "";
      }
      this._streamingText += data.content;
      this._renderStreamingBubble(this._streamingEl, this._streamingText);
      return;
    }

    if (data.type === "done") {
      // Finalise the streaming bubble (or fall through if no chunks arrived)
      this.hideTypingIndicator();
      this.sendButton.disabled = false;

      let messageElement = this._streamingEl;
      if (!messageElement) {
        // No chunks (pure tool response, very short answer, or fallback)
        messageElement = this.addMessage("", "bot");
      }
      // Freeze the final rendered content
      if (this._streamingText) {
        this._renderStreamingBubble(messageElement, this._streamingText);
      }
      this._streamingEl = null;
      this._streamingText = "";

      // Show tool call summary
      if (data.function_calls && data.function_calls.length > 0) {
        this.addConsolidatedFunctionCallIndicator(data.function_calls);
      }

      // Play TTS
      if (this.ttsEnabled && data.audio_base64) {
        this.playTTS(data.audio_base64, messageElement);
      }
      return;
    }

    if (data.type === "response") {
      // Legacy / fallback full response
      this.hideTypingIndicator();
      this.sendButton.disabled = false;
      if (data.function_calls && data.function_calls.length > 0) {
        this.addConsolidatedFunctionCallIndicator(data.function_calls);
      }
      const messageElement = this.addMessage(data.content, "bot");
      if (this.ttsEnabled && data.audio_base64) {
        this.playTTS(data.audio_base64, messageElement);
      }
    }
  }

  _createStreamingBubble() {
    const messageDiv = document.createElement("div");
    messageDiv.className = "message bot-message streaming";
    const contentDiv = document.createElement("div");
    contentDiv.className = "message-content";
    messageDiv.appendChild(contentDiv);
    this.chatMessages.appendChild(messageDiv);
    this.chatMessages.scrollTop = this.chatMessages.scrollHeight;
    return messageDiv;
  }

  _renderStreamingBubble(el, text) {
    const contentDiv = el.querySelector(".message-content") || el;
    const parsed = typeof marked !== "undefined" ? marked.parse(text) : text;
    const safe = typeof DOMPurify !== "undefined" ? DOMPurify.sanitize(parsed) : parsed;
    contentDiv.innerHTML = safe;
    this.chatMessages.scrollTop = this.chatMessages.scrollHeight;
  }

  addMessage(content, sender) {
    const messageDiv = document.createElement("div");
    messageDiv.className = `message ${sender}-message`;

    // Add message controls
    const controlsDiv = document.createElement("div");
    controlsDiv.className = "message-controls";

    if (sender === "bot") {
      // Add TTS control for bot messages
      const ttsBtn = document.createElement("button");
      ttsBtn.className = "control-btn";
      ttsBtn.innerHTML = "🔊";
      ttsBtn.title = "Play audio";
      ttsBtn.onclick = () => this.playMessageTTS(content, messageDiv);
      controlsDiv.appendChild(ttsBtn);
    }

    messageDiv.appendChild(controlsDiv);

    // Convert markdown-like formatting to HTML
    const formattedContent = this.formatMessage(content);
    messageDiv.innerHTML = controlsDiv.outerHTML + formattedContent;

    // Store message data for export
    const messageData = {
      role: sender,
      content: content,
      timestamp: new Date().toISOString(),
    };

    // Attach message data to the message element
    messageDiv.setAttribute("data-message", JSON.stringify(messageData));
    messageDiv.setAttribute("data-selected", "false");

    // Add click event listener for selection
    messageDiv.addEventListener("click", (e) => {
      // Don't select if clicking on controls
      if (!e.target.closest(".message-controls")) {
        this.toggleMessageSelection(messageDiv);
      }
    });

    this.chatMessages.appendChild(messageDiv);
    this.messages.push(messageData);
    this.scrollToBottom();

    return messageDiv;
  }

  async playMessageTTS(text, messageElement) {
    try {
      const response = await fetch("/api/tts", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          text: text,
          speed: this.speechSpeed,
          max_length: 2000,
          voice: this.selectedVoice,
          model: this.selectedModel,
        }),
      });

      if (!response.ok) {
        throw new Error("TTS request failed");
      }

      const data = await response.json();
      if (data.audio_base64) {
        this.playTTS(data.audio_base64, messageElement);
      }
    } catch (error) {
      console.error("TTS error:", error);
    }
  }

  playTTS(audioBase64, messageElement) {
    try {
      // Stop current audio if playing
      if (this.currentAudio) {
        this.currentAudio.pause();
        this.currentAudio = null;
      }

      // Create audio element (OpenAI TTS returns MP3)
      const audio = new Audio(`data:audio/mp3;base64,${audioBase64}`);
      this.currentAudio = audio;

      // Add visual feedback
      messageElement.classList.add("audio-playing");

      audio.onplay = () => {
        console.log("🔊 Playing TTS audio");
      };

      audio.onended = () => {
        messageElement.classList.remove("audio-playing");
        this.currentAudio = null;
      };

      audio.onerror = (error) => {
        console.error("Audio playback error:", error);
        messageElement.classList.remove("audio-playing");
        this.currentAudio = null;
      };

      // Play the audio
      audio.play().catch((error) => {
        console.error("Error playing audio:", error);
        messageElement.classList.remove("audio-playing");
      });
    } catch (error) {
      console.error("TTS playback error:", error);
    }
  }

  async previewVoice() {
    try {
      const previewText = `Hello, I'm ${this.selectedVoice}. This is how I sound.`;

      const response = await fetch("/api/tts", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          text: previewText,
          speed: this.speechSpeed,
          max_length: 2000,
          voice: this.selectedVoice,
          model: this.selectedModel,
        }),
      });

      if (!response.ok) {
        throw new Error("Voice preview failed");
      }

      const data = await response.json();
      if (data.audio_base64) {
        // Create a temporary element for preview playback
        const tempElement = document.createElement("div");
        this.playTTS(data.audio_base64, tempElement);
      }
    } catch (error) {
      console.error("Voice preview error:", error);
    }
  }

  addConsolidatedFunctionCallIndicator(functionCalls) {
    // Filter out weather calls and count meaningful operations
    const meaningfulCalls = functionCalls.filter((call) => {
      const functionName = call.tool || call.function;
      return (
        functionName &&
        functionName !== "get_weather" &&
        functionName !== "get_current_date_time"
      );
    });

    if (meaningfulCalls.length === 0) return;

    const indicatorDiv = document.createElement("div");
    indicatorDiv.className = "function-call-indicator";

    let description = "🔍 ";

    if (meaningfulCalls.length === 1) {
      const call = meaningfulCalls[0];
      const functionName = call.tool || call.function;
      const args = call.arguments || {};

      switch (functionName) {
        case "search_hotels":
          description += `Found hotels in ${args.destination}`;
          break;
        case "search_flights":
          description += `Found flights from ${args.origin} to ${args.destination}`;
          break;
        case "get_local_activities":
          description += `Found activities in ${args.destination}`;
          break;
        case "exchange_currency":
          description += `Converted ${args.amount} ${args.from_currency} to ${args.to_currency}`;
          break;
        default:
          description += `Completed ${functionName}`;
      }
    } else {
      description += `Completed ${meaningfulCalls.length} searches`;
    }

    indicatorDiv.textContent = description;
    this.chatMessages.appendChild(indicatorDiv);
    this.scrollToBottom();
  }

  addFunctionCallIndicator(functionCall) {
    const indicatorDiv = document.createElement("div");
    indicatorDiv.className = "function-call-indicator";

    const functionName = functionCall.tool || functionCall.function;
    const args = functionCall.arguments || {};

    // Handle undefined function names
    if (!functionName) {
      console.warn("Function call with undefined tool name:", functionCall);
      indicatorDiv.textContent = "🔧 Calling unknown tool...";
      this.chatMessages.appendChild(indicatorDiv);
      this.scrollToBottom();
      return;
    }

    let description = "";
    switch (functionName) {
      case "get_current_date_time":
        description = `📅 Getting current date and time...`;
        break;
      case "search_hotels":
        description = `🏨 Searching hotels in ${args.destination}...`;
        break;
      case "search_flights":
        description = `✈️ Finding flights from ${args.origin} to ${args.destination}...`;
        break;
      case "get_weather":
        // Don't show weather checking indicator in UI
        return;
      case "get_local_activities":
        description = `🎭 Looking up activities in ${args.destination}...`;
        break;
      case "exchange_currency":
        description = `💱 Converting ${args.amount} ${args.from_currency} to ${args.to_currency}...`;
        break;
      default:
        description = `🔧 Calling ${functionName}...`;
    }

    indicatorDiv.textContent = description;
    this.chatMessages.appendChild(indicatorDiv);
    this.scrollToBottom();
  }

  addMemoryIndicator(message) {
    const indicatorDiv = document.createElement("div");
    indicatorDiv.className = "memory-indicator";
    indicatorDiv.textContent = `🧠 ${message}`;
    this.chatMessages.appendChild(indicatorDiv);
    this.scrollToBottom();
  }

  formatMessage(content) {
    // Configure marked for better rendering
    if (typeof marked !== 'undefined') {
      marked.setOptions({
        breaks: true,  // Convert line breaks to <br>
        gfm: true,     // GitHub Flavored Markdown
        sanitize: false,  // We'll use DOMPurify for sanitization
        smartLists: true,
        smartypants: false,
        xhtml: false,
        highlight: function(code, lang) {
          // Syntax highlighting with highlight.js if available
          if (typeof hljs !== 'undefined' && lang && hljs.getLanguage(lang)) {
            try {
              return hljs.highlight(code, { language: lang }).value;
            } catch (err) {
              console.warn('Syntax highlighting failed:', err);
            }
          }
          return code; // Return original code if highlighting fails
        }
      });

      try {
        // Parse markdown to HTML
        const html = marked.parse(content);
        
        // Sanitize the HTML to prevent XSS attacks
        if (typeof DOMPurify !== 'undefined') {
          const sanitized = DOMPurify.sanitize(html, {
            ALLOWED_TAGS: [
              'h1', 'h2', 'h3', 'h4', 'h5', 'h6',
              'p', 'br', 'strong', 'em', 'b', 'i',
              'ul', 'ol', 'li', 'blockquote',
              'code', 'pre', 'a', 'hr',
              'table', 'thead', 'tbody', 'tr', 'th', 'td',
              'div', 'span'
            ],
            ALLOWED_ATTR: ['href', 'title', 'target', 'rel', 'class', 'id']
          });

          // Apply syntax highlighting to any remaining code blocks
          setTimeout(() => {
            if (typeof hljs !== 'undefined') {
              document.querySelectorAll('pre code').forEach((block) => {
                if (!block.classList.contains('hljs')) {
                  hljs.highlightElement(block);
                }
              });
            }
          }, 100);

          return sanitized;
        } else {
          return html;
        }
      } catch (error) {
        console.warn('Markdown parsing failed, falling back to basic formatting:', error);
        // Fallback to basic formatting if marked.js fails
        return this.basicFormatMessage(content);
      }
    } else {
      console.warn('Marked.js not loaded, using basic formatting');
      return this.basicFormatMessage(content);
    }
  }

  basicFormatMessage(content) {
    // Fallback basic formatting (original method)
    return content
      .replace(/\*\*(.*?)\*\*/g, "<strong>$1</strong>") // Bold
      .replace(/\*(.*?)\*/g, "<em>$1</em>") // Italic
      .replace(/`(.*?)`/g, "<code>$1</code>") // Code
      .replace(/^#### (.*$)/gm, "<h4>$1</h4>") // H4 Headers
      .replace(/^### (.*$)/gm, "<h3>$1</h3>") // H3 Headers
      .replace(/^## (.*$)/gm, "<h2>$1</h2>") // H2 Headers
      .replace(/^# (.*$)/gm, "<h1>$1</h1>") // H1 Headers
      .replace(/\n/g, "<br>") // Line breaks
      .replace(/^- (.*$)/gm, "• $1"); // Bullet points
  }

  showTypingIndicator() {
    this.typingIndicator.style.display = "block";
    const textEl = this.typingIndicator.querySelector(".typing-text");
    if (textEl) textEl.textContent = "TravelBot is thinking";
    this.scrollToBottom();
  }

  updateTypingIndicator(text) {
    this.typingIndicator.style.display = "block";
    const textEl = this.typingIndicator.querySelector(".typing-text");
    if (textEl) textEl.textContent = text;
    this.scrollToBottom();
  }

  hideTypingIndicator() {
    this.typingIndicator.style.display = "none";
  }

  scrollToBottom() {
    this.chatMessages.scrollTop = this.chatMessages.scrollHeight;
  }

  toggleMessageSelection(messageElement) {
    const isSelected = messageElement.getAttribute("data-selected") === "true";

    if (isSelected) {
      messageElement.classList.remove("selected");
      messageElement.setAttribute("data-selected", "false");
    } else {
      messageElement.classList.add("selected");
      messageElement.setAttribute("data-selected", "true");
    }

    this.updateExportControls();
  }

  updateExportControls() {
    const selectedMessages = this.chatMessages.querySelectorAll(
      '.message[data-selected="true"]'
    );

    if (selectedMessages.length > 0) {
      this.exportControls.classList.add("show");
      this.selectedCount.textContent = `${selectedMessages.length} message${
        selectedMessages.length > 1 ? "s" : ""
      } selected`;
    } else {
      this.exportControls.classList.remove("show");
    }
  }

  getSelectedMessages() {
    const selectedMessages = [];
    const selectedElements = this.chatMessages.querySelectorAll(
      '.message[data-selected="true"]'
    );

    selectedElements.forEach((messageElement) => {
      const messageData = JSON.parse(messageElement.getAttribute("data-message"));
      selectedMessages.push(messageData);
    });

    return selectedMessages;
  }

  async exportMessages(format) {
    const selectedMessages = this.getSelectedMessages();

    if (selectedMessages.length === 0) {
      alert("Please select at least one message to export.");
      return;
    }

    try {
      const response = await fetch("/api/export", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          messages: selectedMessages,
          format: format,
        }),
      });

      if (!response.ok) {
        throw new Error(`Export failed: ${response.statusText}`);
      }

      // Get filename from response headers or generate default
      const contentDisposition = response.headers.get("Content-Disposition");
      let filename = `chat_export_${new Date()
        .toISOString()
        .slice(0, 19)
        .replace(/:/g, "-")}.${format === "excel" ? "xlsx" : "txt"}`;

      if (contentDisposition) {
        const filenameMatch = contentDisposition.match(/filename=(.+)/);
        if (filenameMatch) {
          filename = filenameMatch[1].replace(/"/g, "");
        }
      }

      // Create blob and download
      const blob = await response.blob();
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      window.URL.revokeObjectURL(url);
      document.body.removeChild(a);

      console.log(
        `✅ Exported ${selectedMessages.length} messages to ${format.toUpperCase()}`
      );
    } catch (error) {
      console.error("Export error:", error);
      alert(`Failed to export messages: ${error.message}`);
    }
  }
}