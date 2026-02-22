import { Injectable } from '@angular/core';
import { HttpClient, HttpErrorResponse } from '@angular/common/http';
import { BehaviorSubject, Observable, firstValueFrom } from 'rxjs';
import { LocalStorageService, LocalTicket, TicketStatus } from './local-storage.service';
import { MatSnackBar } from '@angular/material/snack-bar';

// Interfaces for sync operations
export interface SyncResult {
  localId: string;
  jiraId: string | null;
  status: 'success' | 'failed';
  error: string | null;
}

export interface BulkSyncResult {
  results: SyncResult[];
  total: number;
  successful: number;
  failed: number;
}

export interface SyncProgress {
  current: number;
  total: number;
  currentTicket: string;
  percentage: number;
}

export interface SyncQueueStatus {
  queueSize: number;
  isProcessing: boolean;
  pendingIds: string[];
}

// Backend request/response models
interface TicketCreateData {
  localId: string;
  title: string;
  description: string;
  meetingId?: string | null;
  metadata: {
    transIds: string[];
    topics: string[];
  };
}

interface BulkTicketCreateRequest {
  tickets: TicketCreateData[];
}

@Injectable({
  providedIn: 'root'
})
export class SyncService {
  private readonly API_BASE_URL = '/api';
  
  // BehaviorSubjects for sync progress and status
  private syncProgressSubject = new BehaviorSubject<SyncProgress | null>(null);
  private syncStatusSubject = new BehaviorSubject<string>('idle'); // 'idle' | 'syncing' | 'complete' | 'error'
  
  // Observables for external subscription
  public syncProgress$: Observable<SyncProgress | null> = this.syncProgressSubject.asObservable();
  public syncStatus$: Observable<string> = this.syncStatusSubject.asObservable();
  
  // Sync queue data structure
  private syncQueue: Set<string> = new Set();
  private isProcessingQueue = false;
  private autoSyncEnabled = false;

  constructor(
    private http: HttpClient,
    private localStorageService: LocalStorageService,
    private snackBar: MatSnackBar
  ) {
    // Initialize auto-sync if enabled in settings
    this.loadAutoSyncSettings();
  }

  /**
   * Retry logic with exponential backoff
   * @param fn Function to retry
   * @param maxRetries Maximum number of retries
   * @param baseDelay Base delay in milliseconds
   * @returns Promise with result
   */
  private async retryWithBackoff<T>(
    fn: () => Promise<T>,
    maxRetries: number = 3,
    baseDelay: number = 1000
  ): Promise<T> {
    let lastError: any;
    
    for (let attempt = 0; attempt <= maxRetries; attempt++) {
      try {
        return await fn();
      } catch (error: any) {
        lastError = error;
        
        // Don't retry on authentication errors (401, 403)
        if (error instanceof HttpErrorResponse) {
          if (error.status === 401 || error.status === 403 || error.status === 400) {
            throw error;
          }
        }
        
        // If this was the last attempt, throw the error
        if (attempt === maxRetries) {
          throw error;
        }
        
        // Calculate exponential backoff delay
        const delay = baseDelay * Math.pow(2, attempt);
        console.log(`Retry attempt ${attempt + 1}/${maxRetries} after ${delay}ms`);
        
        // Wait before retrying
        await new Promise(resolve => setTimeout(resolve, delay));
      }
    }
    
    throw lastError;
  }

  /**
   * Load auto-sync settings from localStorage
   */
  private loadAutoSyncSettings(): void {
    const autoSync = localStorage.getItem('autoSyncEnabled');
    if (autoSync === 'true') {
      this.enableAutoSync();
    }
  }

  /**
   * Save auto-sync settings to localStorage
   */
  private saveAutoSyncSettings(): void {
    localStorage.setItem('autoSyncEnabled', this.autoSyncEnabled.toString());
  }

  /**
   * Get current sync progress
   */
  getCurrentProgress(): SyncProgress | null {
    return this.syncProgressSubject.value;
  }

  /**
   * Get current sync status
   */
  getCurrentStatus(): string {
    return this.syncStatusSubject.value;
  }

  /**
   * Update sync progress
   */
  private updateProgress(current: number, total: number, currentTicket: string): void {
    const progress: SyncProgress = {
      current,
      total,
      currentTicket,
      percentage: total > 0 ? Math.round((current / total) * 100) : 0
    };
    this.syncProgressSubject.next(progress);
  }

  /**
   * Clear sync progress
   */
  private clearProgress(): void {
    this.syncProgressSubject.next(null);
  }

  /**
   * Update sync status
   */
  private updateStatus(status: string): void {
    this.syncStatusSubject.next(status);
  }

  /**
   * Sync a single ticket to JIRA
   * @param localId Local ticket ID to sync
   * @returns Promise with sync result
   */
  async syncTicket(localId: string): Promise<SyncResult> {
    try {
      // Retrieve ticket from LocalStorageService
      const ticket = await this.localStorageService.getTicket(localId);
      
      if (!ticket) {
        const errorMsg = 'Ticket not found in local storage';
        this.snackBar.open(errorMsg, 'Close', { duration: 3000 });
        return {
          localId,
          jiraId: null,
          status: 'failed',
          error: errorMsg
        };
      }

      // Prepare ticket data for API
      const ticketData: TicketCreateData = {
        localId: ticket.localId,
        title: ticket.title,
        description: ticket.description,
        meetingId: ticket.meetingId,
        metadata: ticket.metadata
      };

      // Call POST /tickets/bulk with single ticket (with retry logic)
      const request: BulkTicketCreateRequest = {
        tickets: [ticketData]
      };

      const response = await this.retryWithBackoff(
        () => firstValueFrom(
          this.http.post<BulkSyncResult>(
            `${this.API_BASE_URL}/tickets/bulk`,
            request
          )
        ),
        2, // Max 2 retries for single ticket
        1000 // 1 second base delay
      );

      if (!response || response.results.length === 0) {
        throw new Error('No response from server');
      }

      const result = response.results[0];

      // On success: update local ticket with jiraId and status='synced'
      if (result.status === 'success' && result.jiraId) {
        await this.localStorageService.updateTicket(localId, {
          jiraId: result.jiraId,
          status: TicketStatus.SYNCED,
          syncedAt: new Date(),
          syncError: null
        });

        this.snackBar.open(`Ticket "${ticket.title}" synced successfully`, 'Close', { duration: 3000 });

        return {
          localId,
          jiraId: result.jiraId,
          status: 'success',
          error: null
        };
      } else {
        // On failure: update ticket status='failed' and store error
        const errorMessage = result.error || 'Unknown sync error';
        
        await this.localStorageService.updateTicket(localId, {
          status: TicketStatus.FAILED,
          syncError: errorMessage,
          retryCount: ticket.retryCount + 1
        });

        this.snackBar.open(`Failed to sync ticket: ${errorMessage}`, 'Close', { duration: 5000 });

        return {
          localId,
          jiraId: null,
          status: 'failed',
          error: errorMessage
        };
      }
    } catch (error: any) {
      console.error('Sync ticket error:', error);
      
      // Handle network or other errors
      let errorMessage = 'Network error during sync';
      
      if (error instanceof HttpErrorResponse) {
        if (error.status === 401) {
          errorMessage = 'Authentication failed. Please check your credentials.';
        } else if (error.status === 403) {
          errorMessage = 'Access forbidden. Please check your JIRA permissions.';
        } else if (error.status === 0) {
          errorMessage = 'Cannot connect to server. Please check your network connection.';
        } else if (error.error?.detail) {
          errorMessage = error.error.detail;
        }
      } else if (error.message) {
        errorMessage = error.message;
      }
      
      try {
        const ticket = await this.localStorageService.getTicket(localId);
        if (ticket) {
          await this.localStorageService.updateTicket(localId, {
            status: TicketStatus.FAILED,
            syncError: errorMessage,
            retryCount: ticket.retryCount + 1
          });
        }
      } catch (updateError) {
        console.error('Failed to update ticket after sync error:', updateError);
      }

      this.snackBar.open(`Sync failed: ${errorMessage}`, 'Close', { duration: 5000 });

      return {
        localId,
        jiraId: null,
        status: 'failed',
        error: errorMessage
      };
    }
  }

  /**
   * Sync all pending tickets to JIRA
   * @returns Promise with bulk sync result
   */
  async syncAllPending(): Promise<BulkSyncResult> {
    try {
      this.updateStatus('syncing');
      
      // Get all pending tickets from LocalStorageService
      const pendingTickets = await this.localStorageService.getPendingTickets();
      
      if (pendingTickets.length === 0) {
        this.updateStatus('complete');
        this.clearProgress();
        return {
          results: [],
          total: 0,
          successful: 0,
          failed: 0
        };
      }

      // Prepare tickets for bulk API call
      const ticketsData: TicketCreateData[] = pendingTickets.map(ticket => ({
        localId: ticket.localId,
        title: ticket.title,
        description: ticket.description,
        metadata: ticket.metadata
      }));

      const request: BulkTicketCreateRequest = {
        tickets: ticketsData
      };

      // Emit initial progress
      this.updateProgress(0, pendingTickets.length, 'Starting sync...');

      // Call POST /tickets/bulk with all tickets
      const response = await firstValueFrom(
        this.http.post<BulkSyncResult>(
          `${this.API_BASE_URL}/tickets/bulk`,
          request
        )
      );

      if (!response) {
        throw new Error('No response from server');
      }

      // Update local tickets based on results
      let processedCount = 0;
      for (const result of response.results) {
        processedCount++;
        
        const ticket = pendingTickets.find(t => t.localId === result.localId);
        if (!ticket) continue;

        this.updateProgress(processedCount, response.total, ticket.title);

        if (result.status === 'success' && result.jiraId) {
          // Success: update with JIRA ID and mark as synced
          await this.localStorageService.updateTicket(result.localId, {
            jiraId: result.jiraId,
            status: TicketStatus.SYNCED,
            syncedAt: new Date(),
            syncError: null
          });
        } else {
          // Failure: mark as failed and store error
          await this.localStorageService.updateTicket(result.localId, {
            status: TicketStatus.FAILED,
            syncError: result.error || 'Unknown sync error',
            retryCount: ticket.retryCount + 1
          });
        }
      }

      this.updateStatus('complete');
      this.clearProgress();

      return response;
    } catch (error: any) {
      this.updateStatus('error');
      this.clearProgress();
      
      console.error('Bulk sync failed:', error);
      
      let errorMessage = 'Network error during bulk sync';
      
      if (error instanceof HttpErrorResponse) {
        if (error.status === 401) {
          errorMessage = 'Authentication failed. Please check your credentials.';
        } else if (error.status === 403) {
          errorMessage = 'Access forbidden. Please check your JIRA permissions.';
        } else if (error.status === 0) {
          errorMessage = 'Cannot connect to server. Please check your network connection.';
        } else if (error.error?.detail) {
          errorMessage = error.error.detail;
        }
      } else if (error.message) {
        errorMessage = error.message;
      }
      
      this.snackBar.open(`Bulk sync failed: ${errorMessage}`, 'Close', { duration: 5000 });
      
      // Return error result
      return {
        results: [],
        total: 0,
        successful: 0,
        failed: 0
      };
    }
  }

  /**
   * Sync selected tickets to JIRA
   * @param localIds Array of local ticket IDs to sync
   * @returns Promise with bulk sync result
   */
  async syncSelected(localIds: string[]): Promise<BulkSyncResult> {
    try {
      this.updateStatus('syncing');
      
      if (localIds.length === 0) {
        this.updateStatus('complete');
        this.clearProgress();
        return {
          results: [],
          total: 0,
          successful: 0,
          failed: 0
        };
      }

      // Get selected tickets from LocalStorageService
      const tickets: LocalTicket[] = [];
      for (const localId of localIds) {
        const ticket = await this.localStorageService.getTicket(localId);
        if (ticket) {
          tickets.push(ticket);
        }
      }

      if (tickets.length === 0) {
        this.updateStatus('complete');
        this.clearProgress();
        return {
          results: [],
          total: 0,
          successful: 0,
          failed: 0
        };
      }

      // Prepare tickets for bulk API call
      const ticketsData: TicketCreateData[] = tickets.map(ticket => ({
        localId: ticket.localId,
        title: ticket.title,
        description: ticket.description,
        metadata: ticket.metadata
      }));

      const request: BulkTicketCreateRequest = {
        tickets: ticketsData
      };

      // Emit initial progress
      this.updateProgress(0, tickets.length, 'Starting sync...');

      // Call POST /tickets/bulk
      const response = await firstValueFrom(
        this.http.post<BulkSyncResult>(
          `${this.API_BASE_URL}/tickets/bulk`,
          request
        )
      );

      if (!response) {
        throw new Error('No response from server');
      }

      // Update local tickets based on results
      let processedCount = 0;
      for (const result of response.results) {
        processedCount++;
        
        const ticket = tickets.find(t => t.localId === result.localId);
        if (!ticket) continue;

        // Emit progress updates via syncProgress$ Observable
        this.updateProgress(processedCount, response.total, ticket.title);

        if (result.status === 'success' && result.jiraId) {
          // Success: update with JIRA ID and mark as synced
          await this.localStorageService.updateTicket(result.localId, {
            jiraId: result.jiraId,
            status: TicketStatus.SYNCED,
            syncedAt: new Date(),
            syncError: null
          });
        } else {
          // Failure: mark as failed and store error
          await this.localStorageService.updateTicket(result.localId, {
            status: TicketStatus.FAILED,
            syncError: result.error || 'Unknown sync error',
            retryCount: ticket.retryCount + 1
          });
        }
      }

      this.updateStatus('complete');
      this.clearProgress();

      return response;
    } catch (error: any) {
      this.updateStatus('error');
      this.clearProgress();
      
      console.error('Selected sync failed:', error);
      
      let errorMessage = 'Network error during sync';
      
      if (error instanceof HttpErrorResponse) {
        if (error.status === 401) {
          errorMessage = 'Authentication failed. Please check your credentials.';
        } else if (error.status === 403) {
          errorMessage = 'Access forbidden. Please check your JIRA permissions.';
        } else if (error.status === 0) {
          errorMessage = 'Cannot connect to server. Please check your network connection.';
        } else if (error.error?.detail) {
          errorMessage = error.error.detail;
        }
      } else if (error.message) {
        errorMessage = error.message;
      }
      
      this.snackBar.open(`Sync failed: ${errorMessage}`, 'Close', { duration: 5000 });
      
      // Return error result
      return {
        results: [],
        total: 0,
        successful: 0,
        failed: 0
      };
    }
  }

  /**
   * Add a ticket to the sync queue
   * @param localId Local ticket ID to add to queue
   */
  addToQueue(localId: string): void {
    this.syncQueue.add(localId);
  }

  /**
   * Remove a ticket from the sync queue
   * @param localId Local ticket ID to remove from queue
   */
  removeFromQueue(localId: string): void {
    this.syncQueue.delete(localId);
  }

  /**
   * Get the current sync queue status
   * @returns Sync queue status object
   */
  getQueueStatus(): SyncQueueStatus {
    return {
      queueSize: this.syncQueue.size,
      isProcessing: this.isProcessingQueue,
      pendingIds: Array.from(this.syncQueue)
    };
  }

  /**
   * Process the sync queue
   * Syncs all tickets in the queue
   * @returns Promise that resolves when queue processing is complete
   */
  async processQueue(): Promise<void> {
    if (this.isProcessingQueue || this.syncQueue.size === 0) {
      return;
    }

    this.isProcessingQueue = true;

    try {
      const queueIds = Array.from(this.syncQueue);
      this.syncQueue.clear();

      const result = await this.syncSelected(queueIds);
      
      console.log(`Queue processed: ${result.successful} successful, ${result.failed} failed`);
    } catch (error) {
      console.error('Error processing sync queue:', error);
    } finally {
      this.isProcessingQueue = false;
    }
  }

  /**
   * Enable auto-sync on connectivity restore
   * When connectivity is restored, automatically sync pending tickets
   */
  enableAutoSync(): void {
    this.autoSyncEnabled = true;
    this.saveAutoSyncSettings();

    // Subscribe to connectivity changes
    // Note: ConnectivityService will be implemented in task 9
    // For now, we'll use browser online/offline events as a simple implementation
    if (typeof window !== 'undefined') {
      window.addEventListener('online', this.handleConnectivityRestore.bind(this));
    }
  }

  /**
   * Disable auto-sync
   */
  disableAutoSync(): void {
    this.autoSyncEnabled = false;
    this.saveAutoSyncSettings();

    // Unsubscribe from connectivity changes
    if (typeof window !== 'undefined') {
      window.removeEventListener('online', this.handleConnectivityRestore.bind(this));
    }
  }

  /**
   * Handle connectivity restore event
   * Automatically sync pending tickets when connectivity is restored
   */
  private async handleConnectivityRestore(): Promise<void> {
    if (!this.autoSyncEnabled) {
      return;
    }

    console.log('Connectivity restored, auto-syncing pending tickets...');

    try {
      // Wait a bit to ensure connection is stable
      await new Promise(resolve => setTimeout(resolve, 2000));

      // Get pending tickets count
      const pendingTickets = await this.localStorageService.getPendingTickets();
      
      if (pendingTickets.length > 0) {
        console.log(`Auto-syncing ${pendingTickets.length} pending tickets...`);
        const result = await this.syncAllPending();
        console.log(`Auto-sync complete: ${result.successful} successful, ${result.failed} failed`);
      }
    } catch (error) {
      console.error('Auto-sync failed:', error);
    }
  }

  /**
   * Check if auto-sync is enabled
   * @returns True if auto-sync is enabled
   */
  isAutoSyncEnabled(): boolean {
    return this.autoSyncEnabled;
  }
}
