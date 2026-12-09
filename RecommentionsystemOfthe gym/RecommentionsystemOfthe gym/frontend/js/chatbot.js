/**
 * Conversational Fitness, Nutrition & Biometric Assistant Widget
 * Smart Adaptive Gym System
 */

(function () {
  'use strict';

  // Elements
  const fab = document.getElementById('chat-widget-fab');
  const windowEl = document.getElementById('chat-window');
  const closeBtn = document.getElementById('chat-close-btn');
  const clearBtn = document.getElementById('chat-clear-btn');
  const messagesEl = document.getElementById('chat-messages');
  const inputEl = document.getElementById('chat-input-field');
  const sendBtn = document.getElementById('chat-send-btn');
  const suggestionsContainer = document.getElementById('chat-suggestions');

  if (!fab || !windowEl) return;

  // Session ID Management
  let sessionId = sessionStorage.getItem('gym_chatbot_session_id');
  if (!sessionId) {
    sessionId = 'sess_' + Math.random().toString(36).substring(2, 11) + Date.now().toString(36);
    sessionStorage.setItem('gym_chatbot_session_id', sessionId);
  }

  // Toggle Window
  function toggleChat() {
    const isOpen = windowEl.classList.contains('open');
    if (isOpen) {
      windowEl.classList.remove('open');
    } else {
      windowEl.classList.add('open');
      inputEl.focus();
    }
  }

  fab.addEventListener('click', toggleChat);
  closeBtn.addEventListener('click', toggleChat);

  // Markdown Formatter (Safe subset)
  function formatMarkdown(text) {
    if (!text) return '';
    let escaped = text
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;');

    // Bold
    escaped = escaped.replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>');
    // Italic
    escaped = escaped.replace(/\*(.*?)\*/g, '<em>$1</em>');
    // Headers
    escaped = escaped.replace(/^### (.*$)/gim, '<h4 style="margin:8px 0 4px; color:#38bdf8;">$1</h4>');
    escaped = escaped.replace(/^## (.*$)/gim, '<h3 style="margin:10px 0 6px; color:#38bdf8;">$1</h3>');
    // Bullet lists
    escaped = escaped.replace(/^\s*-\s+(.*$)/gim, '<li>$1</li>');
    escaped = escaped.replace(/(<li>.*<\/li>)/gms, '<ul style="margin:4px 0; padding-right:16px;">$1</ul>');
    // Line breaks
    escaped = escaped.replace(/\n/g, '<br>');

    return escaped;
  }

  // Append Message
  function appendMessage(role, content) {
    const msgDiv = document.createElement('div');
    msgDiv.className = `chat-msg ${role}`;

    const contentDiv = document.createElement('div');
    contentDiv.className = 'chat-msg-content';
    contentDiv.innerHTML = formatMarkdown(content);

    const timeDiv = document.createElement('div');
    timeDiv.className = 'chat-msg-time';
    const now = new Date();
    timeDiv.textContent = now.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });

    msgDiv.appendChild(contentDiv);
    msgDiv.appendChild(timeDiv);

    messagesEl.appendChild(msgDiv);
    messagesEl.scrollTop = messagesEl.scrollHeight;
  }

  // Typing Indicator
  let typingEl = null;
  function showTyping() {
    if (typingEl) return;
    typingEl = document.createElement('div');
    typingEl.className = 'chat-typing';
    typingEl.innerHTML = '<span></span><span></span><span></span>';
    messagesEl.appendChild(typingEl);
    messagesEl.scrollTop = messagesEl.scrollHeight;
  }

  function hideTyping() {
    if (typingEl && typingEl.parentNode) {
      typingEl.parentNode.removeChild(typingEl);
    }
    typingEl = null;
  }

  // Send Message API
  async function sendMessage(text) {
    const cleanText = (text || inputEl.value || '').trim();
    if (!cleanText) return;

    appendMessage('user', cleanText);
    inputEl.value = '';
    inputEl.disabled = true;
    sendBtn.disabled = true;
    showTyping();

    try {
      const response = await fetch('/api/v1/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          message: cleanText,
          session_id: sessionId,
        }),
      });

      hideTyping();

      if (!response.ok) {
        throw new Error(`Server returned ${response.status}`);
      }

      const data = await response.json();
      appendMessage('bot', data.response);

      // If calorie calculation completed, show a success highlight or prompt
      if (data.engine_used === 'deterministic_scientific_calculator') {
        // Highlight suggestion chips for meal planning
        updateSuggestionsForNutrition();
      }
    } catch (err) {
      hideTyping();
      appendMessage(
        'bot',
        '⚠️ عذراً يا كابتن، حدث خطأ أثناء الاتصال بالخادم. يرجى التأكد من تشغيل السيرفر والمحاولة مرة أخرى.'
      );
    } finally {
      inputEl.disabled = false;
      sendBtn.disabled = false;
      inputEl.focus();
    }
  }

  // Update suggestion chips dynamically
  function updateSuggestionsForNutrition() {
    suggestionsContainer.innerHTML = `
      <button class="chat-chip" data-msg="اقترحلي وجبات لدايت 2200 سعرة">🥗 اقترح وجبات مناسبة</button>
      <button class="chat-chip" data-msg="بديل لصدور الفراخ">🍗 بديل لصدور الفراخ</button>
      <button class="chat-chip" data-msg="تمرين للصدر العلوي">💪 تمرين للصدر العلوي</button>
      <button class="chat-chip" data-msg="جدول تدريب 4 أيام">📋 جدول تدريب 4 أيام</button>
    `;
    attachChipEvents();
  }

  // Attach Chip Events
  function attachChipEvents() {
    const chips = suggestionsContainer.querySelectorAll('.chat-chip');
    chips.forEach((chip) => {
      chip.addEventListener('click', () => {
        const msg = chip.getAttribute('data-msg');
        if (msg) {
          sendMessage(msg);
        }
      });
    });
  }
  attachChipEvents();

  // Send events
  sendBtn.addEventListener('click', () => sendMessage());

  inputEl.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      sendMessage();
    }
  });

  // Clear Chat History
  clearBtn.addEventListener('click', async () => {
    if (!confirm('هل تريد مسح سجل المحادثة وإعادة تعيين البيانات؟')) return;

    try {
      await fetch(`/api/v1/chat/history/${sessionId}`, { method: 'DELETE' });
    } catch (e) {
      console.warn('Could not clear history on server:', e);
    }

    messagesEl.innerHTML = `
      <div class="chat-msg bot">
        <div class="chat-msg-content">
          أهلاً بك يا بطل! 👋 أنا مساعدك الذكي في منصة <strong>Smart Adaptive Gym</strong>.<br><br>
          أنا هنا لمساعدتك في كل ما تحتاجه:<br>
          1. 🎯 <strong>حساب سعراتك والماكروز بدقة</strong> وفق معادلة Mifflin-St Jeor.<br>
          2. 🥗 <strong>الاستفسار عن الأغذية والوجبات المصرية</strong> والبدائل الصحية المعتمدة.<br>
          3. 💪 <strong>تمارين الجيم وجداول التدريب</strong> وتكنيك الوقاية من الإصابات.<br><br>
          تحب نبدأ بإيه اليوم؟
        </div>
        <div class="chat-msg-time">الآن</div>
      </div>
    `;
  });
})();

