import { useState, useEffect, useRef } from 'react'
import './Sidebar.css'

const Sidebar = ({ conversations, currentConversationId, onConversationSelect, onNewChat, onDeleteConversation, onRenameConversation }) => {
  const [openMenuId, setOpenMenuId] = useState(null)
  const [editingId, setEditingId] = useState(null)
  const [editingTitle, setEditingTitle] = useState('')
  const menuRef = useRef(null)

  // Close menu when clicking outside
  useEffect(() => {
    const handleClickOutside = (event) => {
      // Only close if clicking outside AND not on a menu trigger
      if (!event.target.closest('.conversation-menu')) {
        setOpenMenuId(null)
      }
    }

    document.addEventListener('click', handleClickOutside)
    return () => {
      document.removeEventListener('click', handleClickOutside)
    }
  }, [])
  return (
    <div className="sidebar">
      <div className="sidebar-header">
        <button className="new-chat-btn" onClick={onNewChat}>
          <span className="plus-icon">+</span>
          New Chat
        </button>
      </div>

      <div className="conversations-list">
        {conversations.map((conversation) => (
          <div
            key={conversation.id}
            className={`conversation-item ${
              currentConversationId === conversation.id ? 'active' : ''
            }`}
          >
            <div
              className="conversation-content"
              onClick={() => editingId !== conversation.id && onConversationSelect(conversation.id)}
            >
              <div className="conversation-title">
                {editingId === conversation.id ? (
                  <input
                    type="text"
                    value={editingTitle}
                    onChange={(e) => setEditingTitle(e.target.value)}
                    onBlur={async () => {
                      if (editingTitle.trim() && editingTitle !== conversation.title) {
                        await onRenameConversation(conversation.id, editingTitle.trim())
                      }
                      setEditingId(null)
                      setEditingTitle('')
                    }}
                    onKeyDown={async (e) => {
                      if (e.key === 'Enter') {
                        if (editingTitle.trim() && editingTitle !== conversation.title) {
                          await onRenameConversation(conversation.id, editingTitle.trim())
                        }
                        setEditingId(null)
                        setEditingTitle('')
                      } else if (e.key === 'Escape') {
                        setEditingId(null)
                        setEditingTitle('')
                      }
                    }}
                    className="rename-input"
                    autoFocus
                    onClick={(e) => e.stopPropagation()}
                  />
                ) : (
                  conversation.title || 'New conversation'
                )}
              </div>
              <div className="conversation-date">
                {conversation.updatedAt ? new Date(conversation.updatedAt).toLocaleDateString() : ""}
              </div>
            </div>

            <div className="conversation-menu" ref={menuRef}>
              <button
                className="menu-trigger"
                onClick={(e) => {
                  e.stopPropagation()
                  setOpenMenuId(openMenuId === conversation.id ? null : conversation.id)
                }}
              >
                <svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor">
                  <path d="M12 8c1.1 0 2-.9 2-2s-.9-2-2-2-2 .9-2 2 .9 2 2 2zm0 2c-1.1 0-2 .9-2 2s.9 2 2 2 2-.9 2-2-.9-2-2-2zm0 6c-1.1 0-2 .9-2 2s.9 2 2 2 2-.9 2-2-.9-2-2-2z"/>
                </svg>
              </button>

              {openMenuId === conversation.id && (
                <div className="dropdown-menu">
                  <button
                    className="dropdown-item"
                    onClick={(e) => {
                      e.stopPropagation()
                      setEditingId(conversation.id)
                      setEditingTitle(conversation.title || 'New conversation')
                      setOpenMenuId(null)
                    }}
                  >
                    <svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor">
                      <path d="M3 17.25V21h3.75L17.81 9.94l-3.75-3.75L3 17.25zM20.71 7.04c.39-.39.39-1.02 0-1.41l-2.34-2.34c-.39-.39-1.02-.39-1.41 0l-1.83 1.83 3.75 3.75 1.83-1.83z"/>
                    </svg>
                    Rename
                  </button>
                  <button
                    className="dropdown-item delete-item"
                    onClick={(e) => {
                      e.stopPropagation()
                      onDeleteConversation(conversation.id)
                      setOpenMenuId(null)
                    }}
                  >
                    <svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor">
                      <path d="M6 19c0 1.1.9 2 2 2h8c1.1 0 2-.9 2-2V7H6v12zM19 4h-3.5l-1-1h-5l-1 1H5v2h14V4z"/>
                    </svg>
                    Delete
                  </button>
                </div>
              )}
            </div>
          </div>
        ))}

        {conversations.length === 0 && (
          <div className="empty-state">
            <p>No conversations yet</p>
            <p>Start a new chat to begin</p>
          </div>
        )}
      </div>
    </div>
  )
}

export default Sidebar