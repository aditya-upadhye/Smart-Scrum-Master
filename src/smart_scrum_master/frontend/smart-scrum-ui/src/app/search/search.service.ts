import { Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';

export interface TranscriptSearchRequest {
  query?: string;
  transIds?: string[];
  ticketIds?: string[];
  dateFrom?: string;
  dateTo?: string;
  size?: number;
  useHybrid?: boolean;
}

export interface SearchHit {
  transId: string;
  chunkText: string;
  score: number;
  ticketIds: string[];
  metadata: any;
}

export interface TranscriptSearchResponse {
  hits: SearchHit[];
  total: number;
  query: string;
}

export interface JiraTicketSearchRequest {
  query?: string;
  ticketIds?: string[];
  size?: number;
}

export interface JiraTicketSearchHit {
  ticketId: string;
  title: string;
  description?: string;
  jiraUrl: string;
}

export interface JiraTicketSearchResponse {
  hits: JiraTicketSearchHit[];
  total: number;
  query: string;
}

@Injectable({
  providedIn: 'root'
})
export class SearchService {
  constructor(private http: HttpClient) { }

  searchTranscripts(request: TranscriptSearchRequest): Observable<TranscriptSearchResponse> {
    return this.http.post<TranscriptSearchResponse>('/transcripts/search', request);
  }

  searchJiraTickets(request: JiraTicketSearchRequest): Observable<JiraTicketSearchResponse> {
    return this.http.post<JiraTicketSearchResponse>('/jira/tickets/search', request);
  }
}
