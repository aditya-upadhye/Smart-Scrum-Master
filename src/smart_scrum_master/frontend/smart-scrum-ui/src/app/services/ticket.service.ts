import { Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { firstValueFrom } from 'rxjs';

export interface JiraTicket {
  ticketId: string;
  title: string;
  description: string;
  status: string;
  assignee?: string;
  created: string;
  updated: string;
}

export interface TicketsResponse {
  tickets: JiraTicket[];
  total: number;
}

@Injectable({
  providedIn: 'root'
})
export class TicketService {
  private readonly API_BASE_URL = '';

  constructor(private http: HttpClient) { }

  /**
   * Get tickets from JIRA
   * @param sprintIds Optional sprint IDs to filter by
   * @param ticketIds Optional specific ticket IDs to fetch
   * @returns Promise with JIRA tickets
   */
  async getJiraTickets(sprintIds?: string[], ticketIds?: string[]): Promise<JiraTicket[]> {
    try {
      const params: any = {};

      if (sprintIds && sprintIds.length > 0) {
        params.sprintIds = sprintIds.join(',');
      }

      if (ticketIds && ticketIds.length > 0) {
        params.ticketIds = ticketIds.join(',');
      }

      const response = await firstValueFrom(
        this.http.get<TicketsResponse>(`${this.API_BASE_URL}/tickets`, { params })
      );

      return response.tickets || [];
    } catch (error) {
      console.error('Error fetching JIRA tickets:', error);
      return [];
    }
  }

  /**
   * Get a single ticket from JIRA by ID
   * @param ticketId JIRA ticket ID
   * @returns Promise with JIRA ticket or null
   */
  async getJiraTicket(ticketId: string): Promise<JiraTicket | null> {
    try {
      const ticket = await firstValueFrom(
        this.http.get<JiraTicket>(`${this.API_BASE_URL}/tickets/${ticketId}`)
      );

      return ticket;
    } catch (error) {
      console.error(`Error fetching JIRA ticket ${ticketId}:`, error);
      return null;
    }
  }

  /**
   * Get local tickets from backend OpenSearch
   * @param status Optional status filter (pending, synced, failed)
   * @param limit Maximum number of results
   * @returns Promise with local tickets
   */
  async getLocalTickets(status?: string, limit: number = 100): Promise<JiraTicket[]> {
    try {
      const params: any = { limit };

      if (status) {
        params.status = status;
      }

      const response = await firstValueFrom(
        this.http.get<TicketsResponse>(`${this.API_BASE_URL}/local-tickets`, { params })
      );

      return response.tickets || [];
    } catch (error) {
      console.error('Error fetching local tickets:', error);
      return [];
    }
  }

  /**
   * Get all tickets (both JIRA and local)
   * @returns Promise with all tickets
   */
  async getAllTickets(): Promise<JiraTicket[]> {
    try {
      // Fetch both JIRA and local tickets in parallel
      const [jiraTickets, localTickets] = await Promise.all([
        this.getJiraTickets().catch(() => []),
        this.getLocalTickets().catch(() => [])
      ]);

      // Combine and deduplicate (prefer JIRA version if ticket exists in both)
      const ticketMap = new Map<string, JiraTicket>();

      // Add local tickets first
      localTickets.forEach(ticket => {
        ticketMap.set(ticket.ticketId, ticket);
      });

      // Override with JIRA tickets (they're the source of truth for synced tickets)
      jiraTickets.forEach(ticket => {
        ticketMap.set(ticket.ticketId, ticket);
      });

      return Array.from(ticketMap.values());
    } catch (error) {
      console.error('Error fetching all tickets:', error);
      return [];
    }
  }

  /**
   * Create a local ticket directly in backend OpenSearch
   * @param title Ticket title
   * @param description Ticket description
   * @param meetingId Optional meeting ID
   * @returns Promise with created ticket
   */
  async createLocalTicket(title: string, description: string, meetingId?: string): Promise<JiraTicket> {
    try {
      const formData = new FormData();
      formData.append('title', title);
      formData.append('description', description);
      if (meetingId) {
        formData.append('meeting_id', meetingId);
      }

      const ticket = await firstValueFrom(
        this.http.post<JiraTicket>(`${this.API_BASE_URL}/local-tickets`, formData)
      );

      console.log('✅ Local ticket created in backend:', ticket.ticketId);
      return ticket;
    } catch (error: any) {
      console.error('Error creating local ticket:', error);
      throw error;
    }
  }

  /**
   * Delete a local ticket from backend OpenSearch
   * @param ticketId Ticket ID (local UUID)
   * @returns Promise with deletion result
   */
  async deleteLocalTicket(ticketId: string): Promise<void> {
    try {
      await firstValueFrom(
        this.http.delete(`${this.API_BASE_URL}/local-tickets/${ticketId}`)
      );
      console.log('✅ Local ticket deleted from backend:', ticketId);
    } catch (error: any) {
      console.error('Error deleting local ticket:', error);
      throw error;
    }
  }

  /**
   * Bulk delete local tickets from backend OpenSearch
   * @param ticketIds Array of ticket IDs to delete
   * @returns Promise with deletion results
   */
  async bulkDeleteLocalTickets(ticketIds: string[]): Promise<{ success: number; failed: number }> {
    const results = await Promise.allSettled(
      ticketIds.map(id => this.deleteLocalTicket(id))
    );

    const success = results.filter(r => r.status === 'fulfilled').length;
    const failed = results.filter(r => r.status === 'rejected').length;

    console.log(`✅ Bulk delete complete: ${success} succeeded, ${failed} failed`);
    return { success, failed };
  }

  /**
   * Preview tickets before creation
   * @param topics Topics to create tickets for
   * @param transIds Transcript IDs to use as context
   * @returns Promise with preview tickets
   */
  async previewTickets(topics: string[], transIds: string[]): Promise<{ tickets: any[] }> {
    try {
      const response = await firstValueFrom(
        this.http.post<{ tickets: any[] }>('/tickets/preview', {
          topics,
          transIds
        })
      );
      return response;
    } catch (error: any) {
      console.error('Error previewing tickets:', error);
      throw error;
    }
  }

  /**
   * Create tickets from topics and transcripts with optional filters
   * @param topics Topics to create tickets for
   * @param transIds Transcript IDs to use as context
   * @param epicKey Optional epic key to assign tickets to
   * @param sprintId Optional sprint ID to assign tickets to
   * @param toBacklog Optional flag to send to backlog
   * @returns Promise with created tickets
   */
  async createTickets(
    topics: string[],
    transIds: string[],
    epicKey?: string,
    sprintId?: string,
    toBacklog?: boolean
  ): Promise<{ tickets: any[] }> {
    try {
      const payload: any = {
        topics,
        transIds
      };

      if (epicKey) payload.epicKey = epicKey;
      if (sprintId) payload.sprintId = sprintId;
      if (toBacklog !== undefined) payload.toBacklog = toBacklog;

      const response = await firstValueFrom(
        this.http.post<{ tickets: any[] }>('/tickets', payload)
      );
      return response;
    } catch (error: any) {
      console.error('Error creating tickets:', error);
      throw error;
    }
  }

  /**
   * Get full ticket details by ID
   * @param ticketId Ticket ID (local UUID or JIRA ID)
   * @returns Promise with full ticket details
   */
  async getTicketDetails(ticketId: string): Promise<JiraTicket> {
    try {
      const ticket = await firstValueFrom(
        this.http.get<JiraTicket>(`${this.API_BASE_URL}/local-tickets/${ticketId}`)
      );
      return ticket;
    } catch (error: any) {
      console.error('Error fetching ticket details:', error);
      throw error;
    }
  }

  /**
   * Update ticket title and description
   * @param ticketId Ticket ID (local UUID or JIRA ID)
   * @param title New title
   * @param description New description
   * @returns Promise with updated ticket
   */
  async updateTicket(ticketId: string, title: string, description: string): Promise<JiraTicket> {
    try {
      const ticket = await firstValueFrom(
        this.http.put<JiraTicket>(`${this.API_BASE_URL}/local-tickets/${ticketId}`, {
          title,
          description
        })
      );
      console.log('✅ Ticket updated:', ticketId);
      return ticket;
    } catch (error: any) {
      console.error('Error updating ticket:', error);
      throw error;
    }
  }

  /**
   * Migrate localStorage tickets to backend OpenSearch
   * This runs automatically on app startup to ensure all tickets are in OpenSearch
   * @returns Promise with migration results
   */
  async migrateLocalStorageTickets(): Promise<{ migrated: number; skipped: number; failed: number }> {
    try {
      const STORAGE_KEY = 'scrum_master_tickets';
      const stored = localStorage.getItem(STORAGE_KEY);

      if (!stored) {
        console.log('✅ No localStorage tickets to migrate');
        return { migrated: 0, skipped: 0, failed: 0 };
      }

      const localTickets = JSON.parse(stored);
      if (!Array.isArray(localTickets) || localTickets.length === 0) {
        console.log('✅ No localStorage tickets to migrate');
        return { migrated: 0, skipped: 0, failed: 0 };
      }

      console.log(`🔄 Starting migration of ${localTickets.length} localStorage tickets...`);

      let migrated = 0;
      let skipped = 0;
      let failed = 0;

      // Check which tickets already exist in backend
      const existingTickets = await this.getLocalTickets(undefined, 1000);
      const existingIds = new Set(existingTickets.map(t => t.ticketId));

      for (const ticket of localTickets) {
        try {
          // Skip if already in backend
          if (existingIds.has(ticket.localId)) {
            console.log(`⏭️ Skipping ${ticket.localId} - already in backend`);
            skipped++;
            continue;
          }

          // Create in backend
          const formData = new FormData();
          formData.append('title', ticket.title || 'Untitled');
          formData.append('description', ticket.description || '');
          if (ticket.meetingId) {
            formData.append('meeting_id', ticket.meetingId);
          }

          await firstValueFrom(
            this.http.post<JiraTicket>(`${this.API_BASE_URL}/local-tickets`, formData)
          );

          console.log(`✅ Migrated ticket: ${ticket.localId}`);
          migrated++;
        } catch (error) {
          console.error(`❌ Failed to migrate ticket ${ticket.localId}:`, error);
          failed++;
        }
      }

      console.log(`✅ Migration complete: ${migrated} migrated, ${skipped} skipped, ${failed} failed`);

      // Clear localStorage after successful migration (only if no failures)
      if (failed === 0 && migrated > 0) {
        localStorage.removeItem(STORAGE_KEY);
        console.log('✅ Cleared localStorage after successful migration');
      }

      return { migrated, skipped, failed };
    } catch (error) {
      console.error('❌ Migration error:', error);
      return { migrated: 0, skipped: 0, failed: 0 };
    }
  }

  /**
   * Get sprints from JIRA
   * @returns Observable with sprints
   */
  getSprints() {
    return this.http.get<{ sprints: any[] }>(`${this.API_BASE_URL}/sprints`);
  }

  /**
   * Get epics from JIRA
   * @returns Observable with epics
   */
  getEpics() {
    return this.http.get<{ epics: any[] }>(`${this.API_BASE_URL}/epics`);
  }

  /**
   * Get versions from JIRA
   * @returns Observable with versions
   */
  getVersions() {
    return this.http.get<{ versions: any[] }>(`${this.API_BASE_URL}/versions`);
  }

  /**
   * Update tickets with new information from transcripts
   * @param request Update request with ticket IDs and transcript IDs
   * @returns Observable with updated tickets
   */
  updateTickets(request: { ticketIds: string[]; transIds: string[] }) {
    return this.http.put<{ tickets: any[] }>(`${this.API_BASE_URL}/tickets`, request);
  }
}
