import { Injectable } from '@angular/core';
import { HttpClient, HttpParams, HttpErrorResponse } from '@angular/common/http';
import { Observable, firstValueFrom, BehaviorSubject } from 'rxjs';
import { catchError, retry, tap } from 'rxjs/operators';

export interface MeetingTicket {
  localId?: string;
  jiraId?: string;
  title: string;
  status?: string;
}

export interface Meeting {
  id: string;
  date: string;
  filename: string;
  summary: string;
  participants: string[];
  topics: string[];
  full_text?: string;
  tickets: MeetingTicket[];
  indexed_at?: string;
}

export interface MeetingListItem {
  id: string;
  date: string;
  filename: string;
  summary: string;
  participants: string[];
  topics: string[];
  ticket_count: number;
  pending_ticket_count: number;
}

export interface MeetingsListResponse {
  meetings: MeetingListItem[];
  total: number;
}

export interface MeetingIndexRequest {
  filename: string;
  transcript_text: string;
}

export interface MeetingIndexResponse {
  meeting_id: string;
  message: string;
}

export interface MeetingDeletionSummary {
  meeting_id: string;
  tickets_deleted: number;
  ticket_ids: string[];
}

export interface BulkMeetingDeletionRequest {
  meeting_ids: string[];
  delete_tickets: boolean;
}

export interface BulkMeetingDeletionResult {
  deleted: MeetingDeletionSummary[];
  failed: Array<{ meeting_id: string; error: string }>;
  total: number;
  successful: number;
  failed_count: number;
}

export interface BulkDeleteResult {
  deleted: MeetingDeletionSummary[];
  failed: Array<{ meeting_id: string; error: string }>;
  total: number;
  successful: number;
  failed_count: number;
}

export interface LinkTicketRequest {
  ticket: MeetingTicket;
}

export interface TicketReference {
  localId?: string;
  jiraId?: string;
  title: string;
  status?: string;
}

@Injectable({
  providedIn: 'root'
})
export class MeetingService {
  private readonly apiUrl = '/meetings';
  private readonly MAX_RETRIES = 3;
  private readonly RETRY_DELAY = 1000; // ms

  // Cache for meetings to reduce API calls
  private meetingCache = new Map<string, Meeting>();
  private cacheSubject = new BehaviorSubject<Map<string, Meeting>>(new Map());

  constructor(private http: HttpClient) {}

  // ============================================================================
  // Task 20.2: Meeting CRUD Operations
  // ============================================================================

  /**
   * Get recent meetings list
   * @param limit Maximum number of meetings to return (default: 50)
   * @returns Promise resolving to array of meetings
   */
  async getRecentMeetings(limit: number = 50): Promise<Meeting[]> {
    try {
      const params = new HttpParams().set('limit', limit.toString());
      const response = await firstValueFrom(
        this.http.get<MeetingsListResponse>(`${this.apiUrl}/recent`, { params }).pipe(
          retry({ count: this.MAX_RETRIES, delay: this.RETRY_DELAY }),
          catchError(this.handleError)
        )
      );
      
      // Convert MeetingListItem to Meeting format
      return response.meetings.map(item => ({
        id: item.id,
        date: item.date,
        filename: item.filename,
        summary: item.summary,
        participants: item.participants,
        topics: item.topics,
        tickets: [],
        indexed_at: undefined
      }));
    } catch (error) {
      console.error('Error fetching recent meetings:', error);
      throw new Error('Failed to fetch recent meetings. Please try again.');
    }
  }

  /**
   * Get detailed information about a specific meeting
   * @param meetingId Meeting document ID
   * @returns Promise resolving to meeting details
   */
  async getMeeting(meetingId: string): Promise<Meeting> {
    // Check cache first
    if (this.meetingCache.has(meetingId)) {
      return this.meetingCache.get(meetingId)!;
    }

    try {
      const meeting = await firstValueFrom(
        this.http.get<Meeting>(`${this.apiUrl}/${meetingId}`).pipe(
          retry({ count: this.MAX_RETRIES, delay: this.RETRY_DELAY }),
          tap(m => this.updateCache(meetingId, m)),
          catchError(this.handleError)
        )
      );
      
      return meeting;
    } catch (error) {
      console.error(`Error fetching meeting ${meetingId}:`, error);
      throw new Error(`Failed to fetch meeting details. Please try again.`);
    }
  }

  /**
   * Index a new meeting transcript from a file
   * @param file File containing the transcript
   * @returns Promise resolving to the meeting ID
   */
  async indexMeeting(file: File): Promise<string> {
    try {
      // Read file content
      const transcriptText = await this.readFileAsText(file);
      
      const request: MeetingIndexRequest = {
        filename: file.name,
        transcript_text: transcriptText
      };

      const response = await firstValueFrom(
        this.http.post<MeetingIndexResponse>(`${this.apiUrl}/index`, request).pipe(
          retry({ count: this.MAX_RETRIES, delay: this.RETRY_DELAY }),
          catchError(this.handleError)
        )
      );

      return response.meeting_id;
    } catch (error) {
      console.error('Error indexing meeting:', error);
      throw new Error('Failed to index meeting transcript. Please try again.');
    }
  }

  /**
   * Search meetings by query string
   * @param query Search query
   * @returns Promise resolving to array of matching meetings
   */
  async searchMeetings(query: string): Promise<Meeting[]> {
    if (!query || query.trim().length === 0) {
      return this.getRecentMeetings();
    }

    try {
      const params = new HttpParams().set('q', query.trim());
      const response = await firstValueFrom(
        this.http.get<MeetingsListResponse>(`${this.apiUrl}/search`, { params }).pipe(
          retry({ count: this.MAX_RETRIES, delay: this.RETRY_DELAY }),
          catchError(this.handleError)
        )
      );

      // Convert MeetingListItem to Meeting format
      return response.meetings.map(item => ({
        id: item.id,
        date: item.date,
        filename: item.filename,
        summary: item.summary,
        participants: item.participants,
        topics: item.topics,
        tickets: [],
        indexed_at: undefined
      }));
    } catch (error) {
      console.error('Error searching meetings:', error);
      throw new Error('Failed to search meetings. Please try again.');
    }
  }

  /**
   * Get recent meetings list (Observable version for backward compatibility)
   * @param limit Maximum number of meetings to return
   */
  getRecentMeetingsObservable(limit: number = 50): Observable<MeetingsListResponse> {
    const params = new HttpParams().set('limit', limit.toString());
    return this.http.get<MeetingsListResponse>(`${this.apiUrl}/recent`, { params });
  }

  /**
   * Get detailed information about a specific meeting (Observable version)
   * @param meetingId Meeting document ID
   */
  getMeetingById(meetingId: string): Observable<Meeting> {
    return this.http.get<Meeting>(`${this.apiUrl}/${meetingId}`);
  }

  // ============================================================================
  // Task 20.3: Deletion Operations
  // ============================================================================

  /**
   * Delete a single meeting
   * @param meetingId Meeting document ID
   * @param deleteTickets Whether to delete associated tickets
   * @returns Promise resolving with deletion result
   */
  async deleteMeeting(meetingId: string, deleteTickets: boolean = false): Promise<{ message: string; ticketsDeleted?: number; ticket_ids?: string[] }> {
    try {
      const params = new HttpParams().set('delete_tickets', deleteTickets.toString());
      const result = await firstValueFrom(
        this.http.delete<{ message: string; ticketsDeleted?: number; ticket_ids?: string[] }>(`${this.apiUrl}/${meetingId}`, { params }).pipe(
          retry({ count: this.MAX_RETRIES, delay: this.RETRY_DELAY }),
          tap(() => this.removeFromCache(meetingId)),
          catchError(this.handleError)
        )
      );
      return result;
    } catch (error) {
      console.error(`Error deleting meeting ${meetingId}:`, error);
      throw new Error('Failed to delete meeting. Please try again.');
    }
  }

  /**
   * Remove a ticket from a meeting
   * @param meetingId Meeting document ID
   * @param ticketId Ticket ID to remove (localId or jiraId)
   * @returns Promise resolving when ticket is removed
   */
  async deleteTicketFromMeeting(meetingId: string, ticketId: string): Promise<void> {
    try {
      const params = new HttpParams().set('delete_from_storage', 'true');
      await firstValueFrom(
        this.http.delete(`${this.apiUrl}/${meetingId}/tickets/${ticketId}`, { params }).pipe(
          retry({ count: this.MAX_RETRIES, delay: this.RETRY_DELAY }),
          tap(() => this.invalidateCache(meetingId)),
          catchError(this.handleError)
        )
      );
    } catch (error) {
      console.error(`Error removing ticket ${ticketId} from meeting ${meetingId}:`, error);
      throw new Error('Failed to remove ticket from meeting. Please try again.');
    }
  }

  /**
   * Bulk delete meetings
   * @param meetingIds List of meeting IDs to delete
   * @param deleteTickets Whether to delete associated tickets
   * @returns Promise resolving to bulk deletion result
   */
  async bulkDeleteMeetings(
    meetingIds: string[],
    deleteTickets: boolean = false
  ): Promise<BulkDeleteResult> {
    try {
      const request: BulkMeetingDeletionRequest = {
        meeting_ids: meetingIds,
        delete_tickets: deleteTickets
      };

      const result = await firstValueFrom(
        this.http.delete<BulkMeetingDeletionResult>(`${this.apiUrl}/bulk`, { body: request }).pipe(
          retry({ count: this.MAX_RETRIES, delay: this.RETRY_DELAY }),
          tap(res => {
            // Remove successfully deleted meetings from cache
            res.deleted.forEach(d => this.removeFromCache(d.meeting_id));
          }),
          catchError(this.handleError)
        )
      );

      return result;
    } catch (error) {
      console.error('Error bulk deleting meetings:', error);
      throw new Error('Failed to delete meetings. Please try again.');
    }
  }

  // ============================================================================
  // Task 20.4: Ticket Linking
  // ============================================================================

  /**
   * Link a ticket to a meeting
   * @param meetingId Meeting document ID
   * @param ticket Ticket reference to link
   * @returns Promise resolving when ticket is linked
   */
  async linkTicketToMeeting(meetingId: string, ticket: TicketReference): Promise<void> {
    try {
      const request: LinkTicketRequest = { ticket };
      await firstValueFrom(
        this.http.post(`${this.apiUrl}/${meetingId}/tickets`, request).pipe(
          retry({ count: this.MAX_RETRIES, delay: this.RETRY_DELAY }),
          tap(() => this.updateCacheAfterLinking(meetingId, ticket)),
          catchError(this.handleError)
        )
      );
    } catch (error) {
      console.error(`Error linking ticket to meeting ${meetingId}:`, error);
      throw new Error('Failed to link ticket to meeting. Please try again.');
    }
  }

  // ============================================================================
  // Helper Methods
  // ============================================================================

  /**
   * Export meeting data as JSON
   * @param meeting Meeting to export
   */
  exportMeeting(meeting: Meeting): void {
    const dataStr = JSON.stringify(meeting, null, 2);
    const dataBlob = new Blob([dataStr], { type: 'application/json' });
    const url = URL.createObjectURL(dataBlob);
    
    const link = document.createElement('a');
    link.href = url;
    link.download = `${meeting.filename}_${meeting.id}.json`;
    link.click();
    
    URL.revokeObjectURL(url);
  }

  /**
   * Read file content as text
   * @param file File to read
   * @returns Promise resolving to file content
   */
  private readFileAsText(file: File): Promise<string> {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(reader.result as string);
      reader.onerror = () => reject(new Error('Failed to read file'));
      reader.readAsText(file);
    });
  }

  /**
   * Update meeting cache
   * @param meetingId Meeting ID
   * @param meeting Meeting data
   */
  private updateCache(meetingId: string, meeting: Meeting): void {
    this.meetingCache.set(meetingId, meeting);
    this.cacheSubject.next(this.meetingCache);
  }

  /**
   * Remove meeting from cache
   * @param meetingId Meeting ID to remove
   */
  private removeFromCache(meetingId: string): void {
    this.meetingCache.delete(meetingId);
    this.cacheSubject.next(this.meetingCache);
  }

  /**
   * Invalidate cache for a meeting (force reload on next access)
   * @param meetingId Meeting ID to invalidate
   */
  private invalidateCache(meetingId: string): void {
    this.meetingCache.delete(meetingId);
    this.cacheSubject.next(this.meetingCache);
  }

  /**
   * Update cache after linking a ticket to a meeting
   * @param meetingId Meeting ID
   * @param ticket Ticket that was linked
   */
  private updateCacheAfterLinking(meetingId: string, ticket: TicketReference): void {
    const cachedMeeting = this.meetingCache.get(meetingId);
    if (cachedMeeting) {
      // Add ticket to cached meeting
      cachedMeeting.tickets.push({
        localId: ticket.localId,
        jiraId: ticket.jiraId,
        title: ticket.title,
        status: ticket.status
      });
      this.updateCache(meetingId, cachedMeeting);
    }
  }

  /**
   * Handle HTTP errors with retry logic
   * @param error HTTP error response
   * @returns Observable that throws a user-friendly error
   */
  private handleError(error: HttpErrorResponse): Observable<never> {
    let errorMessage = 'An unknown error occurred';

    if (error.error instanceof ErrorEvent) {
      // Client-side or network error
      errorMessage = `Network error: ${error.error.message}`;
    } else {
      // Backend error
      switch (error.status) {
        case 400:
          errorMessage = 'Invalid request. Please check your input.';
          break;
        case 401:
          errorMessage = 'Unauthorized. Please check your credentials.';
          break;
        case 404:
          errorMessage = 'Meeting not found.';
          break;
        case 500:
          errorMessage = 'Server error. Please try again later.';
          break;
        case 503:
          errorMessage = 'Service unavailable. Please try again later.';
          break;
        default:
          errorMessage = `Error: ${error.status} - ${error.message}`;
      }
    }

    console.error('HTTP Error:', error);
    throw new Error(errorMessage);
  }

  /**
   * Clear all cached meetings
   */
  clearCache(): void {
    this.meetingCache.clear();
    this.cacheSubject.next(this.meetingCache);
  }

  /**
   * Get cache observable for reactive updates
   */
  getCacheObservable(): Observable<Map<string, Meeting>> {
    return this.cacheSubject.asObservable();
  }
}
