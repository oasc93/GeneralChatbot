const API_BASE_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000/api/v1'
const USER_ID = 'example_user'

class APIError extends Error {
  constructor(message, status, response) {
    super(message)
    this.status = status
    this.response = response
  }
}

export const api = {
  async get(endpoint) {
    const url = `${API_BASE_URL}${endpoint}`
    const response = await fetch(url)
    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}))
      throw new APIError(`HTTP error! status: ${response.status}`, response.status, errorData)
    }
    return response.json()
  },

  async post(endpoint, data) {
    const url = `${API_BASE_URL}${endpoint}`
    console.log('Making POST request to:', url)
    const response = await fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    })
    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}))
      throw new APIError(`HTTP error! status: ${response.status}`, response.status, errorData)
    }
    return response.json()
  },

  async put(endpoint, data) {
    const response = await fetch(`${API_BASE_URL}${endpoint}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    })
    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}))
      throw new APIError(`HTTP error! status: ${response.status}`, response.status, errorData)
    }
    return response.json()
  },

  async delete(endpoint) {
    const response = await fetch(`${API_BASE_URL}${endpoint}`, {
      method: 'DELETE',
    })
    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}))
      throw new APIError(`HTTP error! status: ${response.status}`, response.status, errorData)
    }
    return response.json()
  },

  // Conversation Management
  async createConversation(title = null) {
    return this.post('/chat/conversations/', {
      title,
      user_id: USER_ID
    })
  },

  async getConversations(limit = 50, offset = 0) {
    return this.get(`/chat/conversations/?user_id=${USER_ID}&limit=${limit}&offset=${offset}`)
  },

  async getConversation(conversationId, limit = 100, offset = 0) {
    return this.get(`/chat/conversations/${conversationId}?limit=${limit}&offset=${offset}`)
  },

  async updateConversationTitle(conversationId, title) {
    return this.put(`/chat/conversations/${conversationId}`, { title })
  },

  async deleteConversation(conversationId) {
    return this.delete(`/chat/conversations/${conversationId}`)
  },

  // Chat Streaming
  async streamChat(query, conversationId = null) {
    const url = `${API_BASE_URL}/chat/stream`
    const payload = {
      query,
      conversation_id: conversationId,
      user_id: USER_ID
    }
    console.log('Making STREAM request to:', url)
    console.log('Payload:', payload)
    const response = await fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    })

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}))
      throw new APIError(`HTTP error! status: ${response.status}`, response.status, errorData)
    }

    return response
  },

  // Usage Statistics
  async getUserUsageStats(days = 30) {
    return this.get(`/chat/usage/users/${USER_ID}?days=${days}`)
  },

  async getConversationUsageStats(conversationId) {
    return this.get(`/chat/usage/conversations/${conversationId}`)
  },

  // Health Check
  async getHealthCheck() {
    return this.get('/health/')
  }
}