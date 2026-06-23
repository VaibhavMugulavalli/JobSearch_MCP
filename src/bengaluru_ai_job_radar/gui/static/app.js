document.addEventListener('DOMContentLoaded', () => {
    const chatBox = document.getElementById('chat-box');
    const userInput = document.getElementById('user-input');
    const sendBtn = document.getElementById('send-btn');
    const toolStatus = document.getElementById('tool-status');
    const toolStatusText = toolStatus.querySelector('span');

    function scrollToBottom() {
        chatBox.parentElement.scrollTop = chatBox.parentElement.scrollHeight;
    }

    function appendMessage(role, text) {
        const msgDiv = document.createElement('div');
        msgDiv.className = `message ${role}`;
        
        const avatar = document.createElement('div');
        avatar.className = 'avatar';
        avatar.innerHTML = role === 'ai' ? '<i class="fa-solid fa-robot"></i>' : '<i class="fa-solid fa-user"></i>';
        
        const content = document.createElement('div');
        content.className = 'content';
        
        // Basic markdown-to-html for paragraphs
        const formattedText = text.split('\n\n').map(p => `<p>${p.replace(/\n/g, '<br>')}</p>`).join('');
        content.innerHTML = formattedText;
        
        msgDiv.appendChild(avatar);
        msgDiv.appendChild(content);
        chatBox.appendChild(msgDiv);
        scrollToBottom();
        
        return content; // Return content div so we can append tool chips if needed
    }

    function appendToolChip(container, toolName, success) {
        const chip = document.createElement('div');
        chip.className = 'tool-chip';
        chip.style.color = success ? 'var(--tool-color)' : '#ef4444';
        chip.style.borderColor = success ? 'rgba(16, 185, 129, 0.2)' : 'rgba(239, 68, 68, 0.2)';
        chip.style.background = success ? 'rgba(16, 185, 129, 0.1)' : 'rgba(239, 68, 68, 0.1)';
        chip.innerHTML = `<i class="fa-solid ${success ? 'fa-wrench' : 'fa-triangle-exclamation'}"></i> Used ${toolName}`;
        container.appendChild(chip);
        scrollToBottom();
    }

    async function sendMessage() {
        const text = userInput.value.trim();
        if (!text) return;

        // UI Reset
        userInput.value = '';
        userInput.style.height = 'auto';
        sendBtn.disabled = true;
        appendMessage('user', text);

        let currentAiMessageContent = null;

        try {
            const response = await fetch('/api/chat', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ message: text })
            });

            if (!response.body) throw new Error('No readable stream');
            
            const reader = response.body.getReader();
            const decoder = new TextDecoder();
            
            while (true) {
                const { value, done } = await reader.read();
                if (done) break;
                
                const chunk = decoder.decode(value);
                const lines = chunk.split('\n\n');
                
                for (const line of lines) {
                    if (line.startsWith('data: ')) {
                        const data = JSON.parse(line.slice(6));
                        
                        if (data.type === 'status') {
                            toolStatus.classList.remove('hidden');
                            toolStatusText.textContent = data.content;
                        } 
                        else if (data.type === 'tool_start') {
                            toolStatus.classList.remove('hidden');
                            toolStatusText.textContent = `Running ${data.tool}...`;
                        }
                        else if (data.type === 'tool_end') {
                            if (!currentAiMessageContent) {
                                currentAiMessageContent = appendMessage('ai', '');
                            }
                            appendToolChip(currentAiMessageContent, data.tool, data.success);
                        }
                        else if (data.type === 'message') {
                            toolStatus.classList.add('hidden');
                            if (!currentAiMessageContent) {
                                appendMessage('ai', data.content);
                            } else {
                                // If we already created a block for tool chips, append text above the chips
                                const textDiv = document.createElement('div');
                                textDiv.innerHTML = data.content.split('\n\n').map(p => `<p>${p.replace(/\n/g, '<br>')}</p>`).join('');
                                currentAiMessageContent.insertBefore(textDiv, currentAiMessageContent.firstChild);
                                scrollToBottom();
                            }
                        }
                        else if (data.type === 'error') {
                            toolStatus.classList.add('hidden');
                            appendMessage('ai', `❌ Error: ${data.content}`);
                        }
                        else if (data.type === 'done') {
                            toolStatus.classList.add('hidden');
                            sendBtn.disabled = false;
                            userInput.focus();
                        }
                    }
                }
            }
        } catch (error) {
            console.error(error);
            appendMessage('ai', '❌ Failed to communicate with the server.');
            toolStatus.classList.add('hidden');
            sendBtn.disabled = false;
        }
    }

    sendBtn.addEventListener('click', sendMessage);
    
    userInput.addEventListener('keydown', (e) => {
        if (e.key === 'Enter' && !e.shiftKey) {
            e.preventDefault();
            sendMessage();
        }
    });

    // Auto-resize textarea
    userInput.addEventListener('input', function() {
        this.style.height = 'auto';
        this.style.height = (this.scrollHeight) + 'px';
    });
});
