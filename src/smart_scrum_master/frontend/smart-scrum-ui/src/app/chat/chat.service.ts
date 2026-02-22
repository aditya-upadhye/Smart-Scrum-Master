import { Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';

export interface ChatMessage {
  role: string;
  content: string;
  timestamp: string;
  citations?: string[];
  action?: string;
}

export interface ChatRequest {
  message: string;
  sessionId: string;
  stream?: boolean;
  selectedTranscripts?: string[];
}

export interface ChatResponse {
  response: string;
  sessionId: string;
  citations: string[];
  action?: string;
  actionResult?: any;
}

export interface ChatHistoryRequest {
  sessionId: string;
  limit?: number;
}

export interface ChatHistoryResponse {
  sessionId: string;
  messages: ChatMessage[];
  totalMessages: number;
}

@Injectable({
  providedIn: 'root'
})
export class ChatService {
  // Use relative URL to work with the same server
  private apiUrl = '';

  constructor(private http: HttpClient) {}

  sendMessage(request: ChatRequest): Observable<ChatResponse> {
    return this.http.post<ChatResponse>(`${this.apiUrl}/chat`, request);
  }

  getChatHistory(request: ChatHistoryRequest): Observable<ChatHistoryResponse> {
    return this.http.post<ChatHistoryResponse>(`${this.apiUrl}/chat/history`, request);
  }

  generateSessionId(): string {
    return `session_${Date.now()}_${Math.random().toString(36).substring(2, 9)}`;
  }
}
