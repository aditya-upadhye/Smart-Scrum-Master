import { Injectable } from '@angular/core';
import { BehaviorSubject, Observable } from 'rxjs';

export interface ChatMessage {
  role: string;
  content: string;
  timestamp: Date;
  citations?: string[];
  action?: string;
  actionResult?: any;
}

export interface ChatSession {
  id: string;
  name: string;
  meetingId?: string;
  messages: ChatMessage[];
  createdAt: Date;
  updatedAt: Date;
}

@Injectable({
  providedIn: 'root'
})
export class SessionService {
  private sessions = new Map<string, ChatSession>();
  private currentSessionId: string | null = null;
  
  private currentSessionSubject = new BehaviorSubject<ChatSession | undefined>(undefined);
  public currentSession$: Observable<ChatSession | undefined> = this.currentSessionSubject.asObservable();

  constructor() {
    // Load sessions from localStorage on init
    this.loadSessionsFromStorage();
  }

  /**
   * Create a new chat session
   * @param meetingId Optional meeting ID to link the session to
   * @returns The new session ID
   */
  createSession(meetingId?: string): string {
    const sessionId = this.generateSessionId();
    const now = new Date();
    
    const session: ChatSession = {
      id: sessionId,
      name: meetingId ? `Meeting Session` : `Chat ${this.sessions.size + 1}`,
      meetingId,
      messages: [],
      createdAt: now,
      updatedAt: now
    };

    this.sessions.set(sessionId, session);
    this.currentSessionId = sessionId;
    this.currentSessionSubject.next(session);
    this.saveSessionsToStorage();
    
    return sessionId;
  }

  /**
   * Get a session by ID
   * @param sessionId The session ID
   * @returns The session or undefined if not found
   */
  getSession(sessionId: string): ChatSession | undefined {
    return this.sessions.get(sessionId);
  }

  /**
   * Get the current active session
   * @returns The current session or undefined
   */
  getCurrentSession(): ChatSession | undefined {
    if (!this.currentSessionId) {
      return undefined;
    }
    return this.sessions.get(this.currentSessionId);
  }

  /**
   * Switch to a different session
   * @param sessionId The session ID to switch to
   */
  switchSession(sessionId: string): void {
    const session = this.sessions.get(sessionId);
    if (session) {
      this.currentSessionId = sessionId;
      this.currentSessionSubject.next(session);
      this.saveSessionsToStorage();
    }
  }

  /**
   * Get all sessions
   * @returns Array of all sessions
   */
  getAllSessions(): ChatSession[] {
    return Array.from(this.sessions.values()).sort((a, b) => 
      b.updatedAt.getTime() - a.updatedAt.getTime()
    );
  }

  /**
   * Add a message to the current session
   * @param message The message to add
   */
  addMessage(message: ChatMessage): void {
    const session = this.getCurrentSession();
    if (session) {
      session.messages.push(message);
      session.updatedAt = new Date();
      this.currentSessionSubject.next(session);
      this.saveSessionsToStorage();
    }
  }

  /**
   * Rename a session
   * @param sessionId The session ID
   * @param newName The new name
   */
  renameSession(sessionId: string, newName: string): void {
    const session = this.sessions.get(sessionId);
    if (session) {
      session.name = newName;
      session.updatedAt = new Date();
      if (this.currentSessionId === sessionId) {
        this.currentSessionSubject.next(session);
      }
      this.saveSessionsToStorage();
    }
  }

  /**
   * Delete a session
   * @param sessionId The session ID to delete
   */
  deleteSession(sessionId: string): void {
    this.sessions.delete(sessionId);
    
    // If deleting current session, switch to another or create new
    if (this.currentSessionId === sessionId) {
      const remainingSessions = this.getAllSessions();
      if (remainingSessions.length > 0) {
        this.switchSession(remainingSessions[0].id);
      } else {
        this.currentSessionId = null;
        this.currentSessionSubject.next(undefined);
      }
    }
    
    this.saveSessionsToStorage();
  }

  /**
   * Clear all messages in the current session
   */
  clearCurrentSession(): void {
    const session = this.getCurrentSession();
    if (session) {
      session.messages = [];
      session.updatedAt = new Date();
      this.currentSessionSubject.next(session);
      this.saveSessionsToStorage();
    }
  }

  /**
   * Generate a unique session ID
   */
  private generateSessionId(): string {
    return `session_${Date.now()}_${Math.random().toString(36).substring(2, 9)}`;
  }

  /**
   * Save sessions to localStorage
   */
  private saveSessionsToStorage(): void {
    try {
      const sessionsArray = Array.from(this.sessions.entries()).map(([_, session]) => ({
        ...session,
        createdAt: session.createdAt.toISOString(),
        updatedAt: session.updatedAt.toISOString(),
        messages: session.messages.map(msg => ({
          ...msg,
          timestamp: msg.timestamp instanceof Date ? msg.timestamp.toISOString() : msg.timestamp
        }))
      }));
      
      localStorage.setItem('chatSessions', JSON.stringify(sessionsArray));
      if (this.currentSessionId) {
        localStorage.setItem('currentSessionId', this.currentSessionId);
      }
    } catch (error) {
      console.error('Error saving sessions to storage:', error);
    }
  }

  /**
   * Load sessions from localStorage
   */
  private loadSessionsFromStorage(): void {
    try {
      const sessionsJson = localStorage.getItem('chatSessions');
      if (sessionsJson) {
        const sessionsArray = JSON.parse(sessionsJson);
        sessionsArray.forEach((sessionData: any) => {
          const session: ChatSession = {
            ...sessionData,
            createdAt: new Date(sessionData.createdAt),
            updatedAt: new Date(sessionData.updatedAt),
            messages: sessionData.messages.map((msg: any) => ({
              ...msg,
              timestamp: new Date(msg.timestamp)
            }))
          };
          this.sessions.set(session.id, session);
        });
      }

      const savedCurrentSessionId = localStorage.getItem('currentSessionId');
      if (savedCurrentSessionId && this.sessions.has(savedCurrentSessionId)) {
        this.currentSessionId = savedCurrentSessionId;
        this.currentSessionSubject.next(this.sessions.get(savedCurrentSessionId));
      }
    } catch (error) {
      console.error('Error loading sessions from storage:', error);
    }
  }
}
