import { useState, useRef, useEffect } from 'react'
import { api } from '../services/api'
import './ChatArea.css'

const ChatArea = ({ currentConversation, onSendMessage, isLoading: parentIsLoading }) => {
  const [message, setMessage] = useState('')
  const [usageStats, setUsageStats] = useState(null)
  const textareaRef = useRef(null)
  const messagesEndRef = useRef(null)
  const messagesContainerRef = useRef(null)

  useEffect(() => {
    scrollToBottom()
  }, [currentConversation?.messages])

  // Fetch usage stats when conversation changes
  useEffect(() => {
    if (currentConversation?.id) {
      fetchUsageStats()
    } else {
      setUsageStats(null)
    }
  }, [currentConversation?.id])

  // Listen for usage stats refresh events
  useEffect(() => {
    const handleRefreshUsageStats = (event) => {
      if (event.detail.conversationId === currentConversation?.id) {
        fetchUsageStats()
      }
    }

    window.addEventListener('refreshUsageStats', handleRefreshUsageStats)
    return () => {
      window.removeEventListener('refreshUsageStats', handleRefreshUsageStats)
    }
  }, [currentConversation?.id])


  const fetchUsageStats = async () => {
    try {
      const stats = await api.getConversationUsageStats(currentConversation.id)
      setUsageStats(stats)
    } catch (error) {
      console.error('Error fetching usage stats:', error)
      setUsageStats(null)
    }
  }

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }

  const handleSubmit = async (e) => {
    e.preventDefault()
    if (!message.trim() || parentIsLoading) return

    const userMessage = message.trim()
    setMessage('')
    await onSendMessage(userMessage)
  }

  const handleKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      handleSubmit(e)
    }
  }

  const formatMessage = (text) => {
    return text.split('\n').map((line, i) => (
      <span key={i}>
        {line}
        {i < text.split('\n').length - 1 && <br />}
      </span>
    ))
  }

  return (
    <div className="chat-area">
      {currentConversation && (
        <div className="conversation-header">
          <h1 className="conversation-title">
            {currentConversation.title || 'New conversation'}
          </h1>
          {usageStats && (
            <div className="usage-stats">
              <span className="stat-item">
                {usageStats.total_tokens || 0} tokens
              </span>
              <span className="stat-separator">•</span>
              <span className="stat-item">
                ${(usageStats.total_cost || 0).toFixed(6)}
              </span>
            </div>
          )}
        </div>
      )}

      <div className="messages-container" ref={messagesContainerRef}>
        {!currentConversation && (
          <div className="welcome-screen">
            <div className="welcome-content">
              <h1>How can I help you today?</h1>
              <p>Start a conversation by typing a message below</p>
            </div>
          </div>
        )}

        {currentConversation && (
          <div className="messages-content">
            {currentConversation?.messages?.map((msg, index) => (
              <div key={index} className={`message ${msg.role}`}>
                <div className="message-content">
                  {formatMessage(msg.content)}
                </div>
              </div>
            ))}

            {parentIsLoading && (
              <div className="message assistant">
                <div className="message-content">
                  <div className="typing-indicator">
                    <span></span>
                    <span></span>
                    <span></span>
                  </div>
                </div>
              </div>
            )}

            <div ref={messagesEndRef} />
            <div style={{ height: '60px' }}></div>
          </div>
        )}
      </div>

      <div className="input-container">
        <form onSubmit={handleSubmit} className="message-form">
          <div className="textarea-container">
            <textarea
              ref={textareaRef}
              value={message}
              onChange={(e) => setMessage(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder="Message Claude..."
              rows={1}
              disabled={parentIsLoading}
              className="message-input"
            />
            <button
              type="submit"
              disabled={!message.trim() || parentIsLoading}
              className="send-button"
            >
              <svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor">
                <path d="M2.01 21L23 12 2.01 3 2 10l15 2-15 2z"/>
              </svg>
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}

export default ChatArea