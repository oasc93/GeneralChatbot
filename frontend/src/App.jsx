import { useState, useEffect } from 'react'
import { Routes, Route, useParams, useNavigate } from 'react-router-dom'
import { api } from './services/api'
import Sidebar from './components/Sidebar'
import ChatArea from './components/ChatArea'
import './App.css'

function ChatPage() {
  const { conversationId } = useParams()
  const navigate = useNavigate()
  const [conversations, setConversations] = useState([])
  const [currentConversationId, setCurrentConversationId] = useState(conversationId || null)
  const [isLoading, setIsLoading] = useState(false)

  // Load conversations on app start
  useEffect(() => {
    loadConversations()
  }, [])

  // Sync URL with conversation ID changes
  useEffect(() => {
    if (currentConversationId && currentConversationId !== conversationId) {
      navigate(`/chat/${currentConversationId}`, { replace: true })
    } else if (!currentConversationId && conversationId) {
      navigate('/', { replace: true })
    }
  }, [currentConversationId, conversationId, navigate])

  // Load conversation from URL after conversations are loaded
  useEffect(() => {
    if (conversationId && conversations.length > 0) {
      // Check if conversation exists and doesn't have messages loaded
      const conversation = conversations.find(c => c.id === conversationId)
      if (conversation && !conversation.messages) {
        loadConversationFromUrl(conversationId)
      }
    }
  }, [conversationId, conversations])

  const loadConversationFromUrl = async (conversationId) => {
    try {
      const convData = await api.getConversation(conversationId)

      setConversations(prev => prev.map(conv => {
        if (conv.id === conversationId) {
          return {
            ...conv,
            messages: convData.messages.map(msg => ({
              role: msg.role,
              content: msg.content,
              timestamp: msg.created_at
            }))
          }
        }
        return conv
      }))
      setCurrentConversationId(conversationId)
    } catch (error) {
      console.error('Error loading conversation from URL:', error)
      // If conversation doesn't exist, redirect to home
      navigate('/')
    }
  }

  const loadConversations = async () => {
    try {
      const conversationsData = await api.getConversations()
      const mappedConversations = conversationsData.map(conv => ({
        id: conv.conversation_id,
        title: conv.title || 'New conversation',
        createdAt: conv.created_at,
        updatedAt: conv.updated_at,
        messageCount: conv.message_count || 0
      }))

      // Sort by updatedAt descending to ensure most recent conversations first
      mappedConversations.sort((a, b) => new Date(b.updatedAt) - new Date(a.updatedAt))


      setConversations(mappedConversations)
    } catch (error) {
      console.error('Error loading conversations:', error)
    }
  }

  // Get current conversation details when selected
  const currentConversation = conversations.find(c => c.id === currentConversationId)

  const handleNewChat = () => {
    setCurrentConversationId(null)
    navigate('/')
  }

  const handleConversationSelect = async (conversationId) => {
    setCurrentConversationId(conversationId)
    navigate(`/chat/${conversationId}`)

    // Load conversation messages if not already loaded
    try {
      const convData = await api.getConversation(conversationId)
      setConversations(prev => prev.map(conv => {
        if (conv.id === conversationId) {
          return {
            ...conv,
            messages: convData.messages.map(msg => ({
              role: msg.role,
              content: msg.content,
              timestamp: msg.created_at
            }))
          }
        }
        return conv
      }))
    } catch (error) {
      console.error('Error loading conversation:', error)
    }
  }

  const handleDeleteConversation = async (conversationId) => {
    try {
      await api.deleteConversation(conversationId)

      // Remove from local state
      setConversations(prev => prev.filter(conv => conv.id !== conversationId))

      // If we deleted the current conversation, clear the selection
      if (currentConversationId === conversationId) {
        setCurrentConversationId(null)
      }
    } catch (error) {
      console.error('Error deleting conversation:', error)
    }
  }

  const handleRenameConversation = async (conversationId, newTitle) => {
    try {
      await api.updateConversationTitle(conversationId, newTitle)

      // Update local state
      setConversations(prev => prev.map(conv =>
        conv.id === conversationId
          ? { ...conv, title: newTitle }
          : conv
      ))
    } catch (error) {
      console.error('Error renaming conversation:', error)
    }
  }

  const handleSendMessage = async (messageContent) => {
    setIsLoading(true)

    try {
      const userMessage = {
        role: 'user',
        content: messageContent,
        timestamp: new Date().toISOString()
      }

      // If existing conversation, add message immediately
      if (currentConversationId) {
        setConversations(prev => {
          return prev.map(conv => {
            if (conv.id === currentConversationId) {
              return {
                ...conv,
                messages: [...(conv.messages || []), userMessage]
              }
            }
            return conv
          })
        })
      }

      // Start streaming response
      const response = await api.streamChat(messageContent, currentConversationId)
      const reader = response.body.getReader()
      const decoder = new TextDecoder()

      let assistantResponse = ''
      let actualConversationId = currentConversationId

      try {
        while (true) {
          const { done, value } = await reader.read()
          if (done) break

          const chunk = decoder.decode(value)
          const lines = chunk.split('\n')

          for (const line of lines) {
            if (line.startsWith('data: ')) {
              try {
                const data = JSON.parse(line.slice(6))

                if (data.type === 'metadata') {
                  actualConversationId = data.conversation_id

                  // If this was a new conversation, create it now with the real ID
                  if (!currentConversationId) {
                    const newConversation = {
                      id: actualConversationId,
                      title: messageContent.slice(0, 50) + (messageContent.length > 50 ? '...' : ''),
                      messages: [userMessage],
                      messageCount: 1
                    }
                    setConversations(prev => [newConversation, ...prev])
                    setCurrentConversationId(actualConversationId)
                  }
                } else if (data.type === 'content') {
                  assistantResponse += data.content

                  // Update UI with streaming content
                  setConversations(prev => prev.map(conv => {
                    if (conv.id === actualConversationId) {
                      const messages = conv.messages || []
                      const lastMessage = messages[messages.length - 1]

                      if (lastMessage && lastMessage.role === 'assistant') {
                        // Update existing assistant message
                        return {
                          ...conv,
                          messages: [
                            ...messages.slice(0, -1),
                            { ...lastMessage, content: assistantResponse }
                          ]
                        }
                      } else {
                        // Add new assistant message
                        return {
                          ...conv,
                          messages: [
                            ...messages,
                            {
                              role: 'assistant',
                              content: assistantResponse,
                              timestamp: new Date().toISOString()
                            }
                          ]
                        }
                      }
                    }
                    return conv
                  }))
                } else if (data.type === 'error') {
                  console.error('Streaming error:', data.error)
                  throw new Error(data.error)
                } else if (data.type === 'done') {
                  // Update title if provided
                  if (data.updated_title && actualConversationId) {
                    setConversations(prev => prev.map(conv => {
                      if (conv.id === actualConversationId) {
                        return {
                          ...conv,
                          title: data.updated_title
                        }
                      }
                      return conv
                    }))
                  }

                  // Reload conversations to get proper backend timestamps and sorting
                  if (actualConversationId) {
                    setTimeout(() => {
                      window.dispatchEvent(new CustomEvent('refreshUsageStats', {
                        detail: { conversationId: actualConversationId }
                      }))
                      loadConversations()
                    }, 1000)
                  }
                }
              } catch (parseError) {
                console.error('Error parsing streaming data:', parseError)
              }
            }
          }
        }
      } finally {
        reader.releaseLock()
      }

    } catch (error) {
      console.error('Error sending message:', error)

      // Add error message to current conversation if it exists
      if (currentConversationId) {
        const errorMessage = {
          role: 'assistant',
          content: `Sorry, there was an error processing your message: ${error.message}`,
          timestamp: new Date().toISOString()
        }

        setConversations(prev => prev.map(conv => {
          if (conv.id === currentConversationId) {
            return {
              ...conv,
              messages: [...(conv.messages || []), errorMessage]
            }
          }
          return conv
        }))
      }
    } finally {
      setIsLoading(false)
    }
  }

  return (
    <div className="app">
      <Sidebar
        conversations={conversations}
        currentConversationId={currentConversationId}
        onConversationSelect={handleConversationSelect}
        onNewChat={handleNewChat}
        onDeleteConversation={handleDeleteConversation}
        onRenameConversation={handleRenameConversation}
      />
      <ChatArea
        currentConversation={currentConversation}
        onSendMessage={handleSendMessage}
        isLoading={isLoading}
      />
    </div>
  )
}

function App() {
  return (
    <Routes>
      <Route path="/" element={<ChatPage />} />
      <Route path="/chat/:conversationId" element={<ChatPage />} />
    </Routes>
  )
}

export default App
