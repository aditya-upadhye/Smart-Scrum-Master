import { Component, OnInit, OnDestroy } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { MatCardModule } from '@angular/material/card';
import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';
import { MatListModule } from '@angular/material/list';
import { MatChipsModule } from '@angular/material/chips';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { MatCheckboxModule } from '@angular/material/checkbox';
import { MatToolbarModule } from '@angular/material/toolbar';
import { MatBadgeModule } from '@angular/material/badge';
import { MatTooltipModule } from '@angular/material/tooltip';
import { MatSnackBar, MatSnackBarModule } from '@angular/material/snack-bar';
import { MatDialog, MatDialogModule } from '@angular/material/dialog';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { Router, NavigationEnd } from '@angular/router';
import { HttpClient } from '@angular/common/http';
import { filter, Subscription, firstValueFrom } from 'rxjs';
import { LocalStorageService, LocalTicket, TicketStatus } from '../services/local-storage.service';
import { SyncService, BulkSyncResult } from '../services/sync.service';
import { ConnectivityService } from '../services/connectivity.service';
import { TicketService, JiraTicket } from '../services/ticket.service';
import { TicketStatusBadgeComponent } from './ticket-status-badge.component';
import { SyncResultDialogComponent } from './sync-result-dialog.component';
import { RetryDialogComponent } from '../shared/retry-dialog.component';
import { TicketEditDialogComponent } from './ticket-edit-dialog.component';

@Component({
  selector: 'app-tickets',
  standalone: true,
  imports: [
    CommonModule,
    FormsModule,
    MatCardModule,
    MatButtonModule,
    MatIconModule,
    MatListModule,
    MatChipsModule,
    MatProgressSpinnerModule,
    MatCheckboxModule,
    MatToolbarModule,
    MatBadgeModule,
    MatTooltipModule,
    MatSnackBarModule,
    MatDialogModule,
    MatProgressBarModule,
    MatFormFieldModule,
    MatInputModule,
    TicketStatusBadgeComponent
  ],
  templateUrl: './tickets.component.html',
  styleUrls: ['./tickets.component.scss']
})
export class TicketsComponent implements OnInit, OnDestroy {
  tickets: LocalTicket[] = [];
  jiraTickets: any[] = [];  // Fetched JIRA tickets
  filteredTickets: LocalTicket[] = [];
  searchQuery: string = '';
  selectedTickets: Set<string> = new Set();
  TicketStatus = TicketStatus;
  isLoading = false;
  isSyncing = false;
  syncProgress = 0;
  isOnline = false;
  jiraConnected = false;
  showingJiraTickets = false;  // Toggle between local and JIRA tickets
  jiraBaseUrl = '';  // JIRA base URL for links
  
  newTicketTitle = '';
  newTicketDescription = '';
  showCreateForm = false;

  private subscriptions: Subscription[] = [];

  constructor(
    private localStorageService: LocalStorageService,
    private syncService: SyncService,
    private connectivityService: ConnectivityService,
    private ticketService: TicketService,
    private snackBar: MatSnackBar,
    private dialog: MatDialog,
    private router: Router,
    private http: HttpClient
  ) {}

  ngOnInit() {
    console.log('🎫 TicketsComponent initialized');
    this.loadTickets();
    this.loadJiraBaseUrl();
    
    // Subscribe to connectivity
    this.subscriptions.push(
      this.connectivityService.isOnline$.subscribe(online => {
        this.isOnline = online;
      })
    );
    
    this.subscriptions.push(
      this.connectivityService.jiraStatus$.subscribe(status => {
        this.jiraConnected = status === 'connected';
      })
    );
    
    // Subscribe to sync progress
    this.subscriptions.push(
      this.syncService.syncProgress$.subscribe(progress => {
        this.syncProgress = progress ? progress.percentage : 0;
      })
    );
    
    this.subscriptions.push(
      this.syncService.syncStatus$.subscribe(status => {
        this.isSyncing = status === 'syncing';
      })
    );

    // Reload on navigation
    this.subscriptions.push(
      this.router.events.pipe(
        filter(event => event instanceof NavigationEnd)
      ).subscribe((event: NavigationEnd) => {
        if (event.url === '/tickets' || event.url.startsWith('/tickets')) {
          console.log('🔄 Navigation detected, reloading tickets');
          this.loadTickets();
        }
      })
    );
  }

  ngOnDestroy() {
    this.subscriptions.forEach(sub => sub.unsubscribe());
  }

  async showLocalTickets() {
    this.showingJiraTickets = false;
    this.jiraTickets = [];
    await this.loadTickets();
  }

  async loadJiraBaseUrl() {
    try {
      const response = await firstValueFrom(
        this.http.get<any>('/credentials/status')
      );
      if (response && response.baseUrl) {
        this.jiraBaseUrl = response.baseUrl;
      }
    } catch (error) {
      console.error('Failed to load JIRA base URL:', error);
    }
  }

  getJiraUrl(ticketId: string): string {
    if (!this.jiraBaseUrl) {
      return '#';
    }
    return `${this.jiraBaseUrl}/browse/${ticketId}`;
  }

  async loadTickets() {
    console.log('📥 Loading tickets from backend...');
    this.isLoading = true;
    try {
      // Try to load from backend first (includes both JIRA and local tickets)
      const backendTickets = await this.ticketService.getAllTickets();
      
      // Convert backend tickets to LocalTicket format
      this.tickets = backendTickets.map((bt: JiraTicket) => ({
        localId: bt.ticketId,
        jiraId: bt.ticketId.match(/^[A-Z]+-\d+$/) ? bt.ticketId : null,
        title: bt.title,
        description: bt.description,
        status: bt.status as TicketStatus || TicketStatus.PENDING,
        createdAt: new Date(bt.created || Date.now()),
        modifiedAt: new Date(bt.updated || Date.now()),
        syncedAt: bt.status === 'SYNCED' ? new Date() : null,
        syncError: null,
        retryCount: 0,
        meetingId: null,
        metadata: {
          transIds: [],
          topics: []
        }
      }));
      
      console.log(`✅ Loaded ${this.tickets.length} tickets from backend`);
      
      // Also load from localStorage as fallback/cache
      const localTickets = await this.localStorageService.getAllTickets();
      
      // Merge with localStorage tickets (for offline-created tickets not yet synced)
      const ticketMap = new Map<string, LocalTicket>();
      this.tickets.forEach(t => ticketMap.set(t.localId, t));
      localTickets.forEach(t => {
        if (!ticketMap.has(t.localId)) {
          ticketMap.set(t.localId, t);
        }
      });
      
      this.tickets = Array.from(ticketMap.values());
      console.log(`✅ Total tickets after merge: ${this.tickets.length}`);
      
      this.filterTickets();
    } catch (error) {
      console.error('❌ Error loading tickets from backend, falling back to localStorage:', error);
      // Fallback to localStorage if backend fails
      try {
        this.tickets = await this.localStorageService.getAllTickets();
        console.log(`✅ Loaded ${this.tickets.length} tickets from localStorage (fallback)`);
        this.filterTickets();
      } catch (localError) {
        console.error('❌ Error loading tickets from localStorage:', localError);
        this.snackBar.open('Failed to load tickets', 'Close', { duration: 3000 });
      }
    } finally {
      this.isLoading = false;
    }
  }

  filterTickets() {
    if (!this.searchQuery || this.searchQuery.trim() === '') {
      this.filteredTickets = [...this.tickets];
      return;
    }

    const query = this.searchQuery.toLowerCase().trim();
    this.filteredTickets = this.tickets.filter(ticket => {
      const matchesLocalId = ticket.localId?.toLowerCase().includes(query);
      const matchesJiraId = ticket.jiraId?.toLowerCase().includes(query);
      const matchesTitle = ticket.title?.toLowerCase().includes(query);
      const matchesDescription = ticket.description?.toLowerCase().includes(query);
      return matchesLocalId || matchesJiraId || matchesTitle || matchesDescription;
    });

    console.log(`Filtered: ${this.filteredTickets.length} of ${this.tickets.length}`);
  }

  async createTicket() {
    if (!this.newTicketTitle.trim()) {
      this.snackBar.open('Please enter a ticket title', 'Close', { duration: 3000 });
      return;
    }

    try {
      this.isLoading = true;
      
      // Create ticket directly in backend OpenSearch (immediately searchable by chat)
      const createdTicket = await this.ticketService.createLocalTicket(
        this.newTicketTitle,
        this.newTicketDescription
      );
      
      console.log('✅ Ticket created in backend:', createdTicket.ticketId);
      
      // Also save to localStorage as cache
      const localTicket: LocalTicket = {
        localId: createdTicket.ticketId,
        jiraId: null,
        title: createdTicket.title,
        description: createdTicket.description,
        status: TicketStatus.PENDING,
        createdAt: new Date(),
        modifiedAt: new Date(),
        syncedAt: null,
        syncError: null,
        retryCount: 0,
        meetingId: null,
        metadata: {
          transIds: [],
          topics: []
        }
      };
      
      await this.localStorageService.saveTicket(localTicket);
      
      this.snackBar.open('Ticket created successfully', 'Close', { duration: 3000 });
      
      // Try to sync to JIRA if online and connected
      if (this.isOnline && this.jiraConnected) {
        const result = await this.syncService.syncTicket(createdTicket.ticketId);
        if (result.status === 'success') {
          this.snackBar.open('Ticket synced to JIRA', 'Close', { duration: 3000 });
        } else {
          this.snackBar.open('Ticket saved offline', 'Close', { duration: 3000 });
        }
      } else {
        this.snackBar.open('Ticket saved offline', 'Close', { duration: 3000 });
      }
      
      this.newTicketTitle = '';
      this.newTicketDescription = '';
      this.showCreateForm = false;
      await this.loadTickets();
    } catch (error) {
      console.error('Error creating ticket:', error);
      this.snackBar.open('Failed to create ticket', 'Close', { duration: 3000 });
    } finally {
      this.isLoading = false;
    }
  }

  toggleCreateForm() {
    this.showCreateForm = !this.showCreateForm;
    if (!this.showCreateForm) {
      this.newTicketTitle = '';
      this.newTicketDescription = '';
    }
  }

  async editTicket(ticket: LocalTicket) {
    try {
      // First get full details
      const fullTicket = await this.ticketService.getTicketDetails(ticket.localId);
      
      const dialogRef = this.dialog.open(TicketEditDialogComponent, {
        data: {
          ticketId: fullTicket.ticketId,
          title: fullTicket.title,
          description: fullTicket.description
        },
        width: '600px'
      });

      dialogRef.afterClosed().subscribe(async result => {
        if (result) {
          try {
            await this.ticketService.updateTicket(
              result.ticketId,
              result.title,
              result.description
            );
            this.snackBar.open('Ticket updated successfully', 'Close', { duration: 3000 });
            await this.loadTickets();
          } catch (error) {
            console.error('Error updating ticket:', error);
            this.snackBar.open('Failed to update ticket', 'Close', { duration: 3000 });
          }
        }
      });
    } catch (error) {
      console.error('Error loading ticket details:', error);
      this.snackBar.open('Failed to load ticket details', 'Close', { duration: 3000 });
    }
  }

  toggleTicketSelection(localId: string) {
    if (this.selectedTickets.has(localId)) {
      this.selectedTickets.delete(localId);
    } else {
      this.selectedTickets.add(localId);
    }
  }

  isTicketSelected(localId: string): boolean {
    return this.selectedTickets.has(localId);
  }

  selectAll() {
    this.tickets.forEach(ticket => this.selectedTickets.add(ticket.localId));
  }

  deselectAll() {
    this.selectedTickets.clear();
  }

  get pendingTicketsCount(): number {
    return this.tickets.filter(t => t.status === TicketStatus.PENDING).length;
  }

  get selectedPendingTickets(): LocalTicket[] {
    return this.tickets.filter(t => 
      this.selectedTickets.has(t.localId) && 
      (t.status === TicketStatus.PENDING || t.status === TicketStatus.FAILED)
    );
  }

  async syncAllPending() {
    if (!this.isOnline || !this.jiraConnected) {
      this.snackBar.open('Cannot sync: No connection to JIRA', 'Close', { duration: 3000 });
      return;
    }

    const pendingTickets = this.tickets.filter(t => 
      t.status === TicketStatus.PENDING || t.status === TicketStatus.FAILED
    );

    if (pendingTickets.length === 0) {
      this.snackBar.open('No pending tickets to sync', 'Close', { duration: 3000 });
      return;
    }

    try {
      this.isSyncing = true;
      const result = await this.syncService.syncAllPending();
      this.showSyncResult(result);
      await this.loadTickets();
    } catch (error) {
      console.error('Error syncing tickets:', error);
      this.snackBar.open('Failed to sync tickets', 'Close', { duration: 3000 });
    } finally {
      this.isSyncing = false;
    }
  }

  async syncSelected() {
    if (!this.isOnline || !this.jiraConnected) {
      this.snackBar.open('Cannot sync: No connection to JIRA', 'Close', { duration: 3000 });
      return;
    }

    if (this.selectedPendingTickets.length === 0) {
      this.snackBar.open('No pending tickets selected', 'Close', { duration: 3000 });
      return;
    }

    // Open enhanced sync dialog
    const { EnhancedSyncDialogComponent } = await import('./enhanced-sync-dialog.component');
    const dialogRef = this.dialog.open(EnhancedSyncDialogComponent, {
      width: '800px',
      maxHeight: '90vh',
      data: { tickets: this.selectedPendingTickets },
      disableClose: true
    });

    const result = await dialogRef.afterClosed().toPromise();
    
    if (result) {
      this.showSyncResult(result);
      await this.loadTickets();
      this.deselectAll();
    }
  }

  async fetchFromJira() {
    if (!this.isOnline || !this.jiraConnected) {
      this.snackBar.open('Cannot fetch: No connection to JIRA', 'Close', { duration: 3000 });
      return;
    }

    // Open JIRA fetch dialog
    const { JiraFetchDialogComponent } = await import('./jira-fetch-dialog.component');
    const dialogRef = this.dialog.open(JiraFetchDialogComponent, {
      width: '700px',
      maxHeight: '90vh',
      disableClose: true
    });

    const result = await dialogRef.afterClosed().toPromise();
    
    if (result && result.tickets) {
      // Store JIRA tickets and display them in the main list
      this.jiraTickets = result.tickets;
      this.showingJiraTickets = true;
      this.tickets = this.jiraTickets.map((jt: any) => ({
        localId: jt.ticketId,
        jiraId: jt.ticketId,
        title: jt.title,
        description: jt.description,
        status: 'SYNCED' as any,
        createdAt: new Date(),
        modifiedAt: new Date(),
        syncedAt: new Date(),
        syncError: null,
        retryCount: 0,
        meetingId: null,
        metadata: { transIds: [], topics: [] },
        assignedSprint: jt.assignedSprint,
        assignedEpic: jt.assignedEpic,
        assignedVersions: jt.assignedVersions
      }));
      this.filterTickets();
      this.snackBar.open(`Showing ${result.tickets.length} JIRA ticket(s)`, 'Show Local', { duration: 5000 })
        .onAction().subscribe(() => {
          this.showLocalTickets();
        });
    }
  }

  async deleteSelected() {
    if (this.selectedTickets.size === 0) {
      this.snackBar.open('No tickets selected', 'Close', { duration: 3000 });
      return;
    }

    const confirmed = confirm(`Delete ${this.selectedTickets.size} selected ticket(s)?`);
    if (!confirmed) return;

    try {
      const localIds = Array.from(this.selectedTickets);
      
      // Delete from both backend OpenSearch AND localStorage
      console.log('🗑️ Deleting tickets from backend and localStorage:', localIds);
      
      // Delete from backend first
      const backendResult = await this.ticketService.bulkDeleteLocalTickets(localIds);
      console.log(`Backend deletion: ${backendResult.success} succeeded, ${backendResult.failed} failed`);
      
      // Also delete from localStorage (for offline tickets or cache)
      await this.localStorageService.bulkDelete(localIds);
      
      this.snackBar.open(`${localIds.length} ticket(s) deleted`, 'Close', { duration: 3000 });
      this.deselectAll();
      await this.loadTickets();
    } catch (error) {
      console.error('Error deleting tickets:', error);
      this.snackBar.open('Failed to delete tickets', 'Close', { duration: 3000 });
    }
  }

  private showSyncResult(result: BulkSyncResult) {
    this.dialog.open(SyncResultDialogComponent, {
      width: '500px',
      data: result
    });
  }

  async retryFailedTicket(ticket: LocalTicket) {
    if (!this.isOnline || !this.jiraConnected) {
      this.snackBar.open('Cannot retry: No connection to JIRA', 'Close', { duration: 3000 });
      return;
    }

    const dialogRef = this.dialog.open(RetryDialogComponent, {
      width: '500px',
      data: {
        title: 'Retry Failed Ticket',
        message: `Do you want to retry syncing "${ticket.title}"?`,
        error: ticket.syncError || 'Unknown error',
        retryCount: ticket.retryCount
      }
    });

    dialogRef.afterClosed().subscribe(async (shouldRetry) => {
      if (shouldRetry) {
        try {
          this.isSyncing = true;
          const result = await this.syncService.syncTicket(ticket.localId);
          
          if (result.status === 'success') {
            this.snackBar.open('Ticket synced successfully!', 'Close', { duration: 3000 });
          } else {
            this.snackBar.open(`Retry failed: ${result.error}`, 'Close', { duration: 5000 });
          }
          
          await this.loadTickets();
        } catch (error) {
          console.error('Error retrying ticket:', error);
          this.snackBar.open('Failed to retry ticket', 'Close', { duration: 3000 });
        } finally {
          this.isSyncing = false;
        }
      }
    });
  }

  copyId(id: string, event?: Event): void {
    if (event) {
      event.stopPropagation();
    }
    navigator.clipboard.writeText(id).then(() => {
      this.snackBar.open(`Copied: ${id}`, 'Close', { duration: 2000 });
    }).catch(err => {
      console.error('Failed to copy:', err);
      this.snackBar.open('Failed to copy ID', 'Close', { duration: 2000 });
    });
  }
}
