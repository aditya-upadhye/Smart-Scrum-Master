import { Component, OnInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { HttpClient } from '@angular/common/http';
import { RouterModule, Router, NavigationEnd } from '@angular/router';
import { filter } from 'rxjs/operators';
import { MatGridListModule } from '@angular/material/grid-list';
import { MatButtonModule } from '@angular/material/button';
import { MatExpansionModule } from '@angular/material/expansion';
import { MatCheckboxModule } from '@angular/material/checkbox';
import { MatDialog, MatDialogModule } from '@angular/material/dialog';
import { MatBottomSheet, MatBottomSheetModule } from '@angular/material/bottom-sheet';
import { MatListModule } from '@angular/material/list';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { MatDividerModule } from '@angular/material/divider';
import { MatToolbarModule } from '@angular/material/toolbar';
import { MatCardModule } from '@angular/material/card';
import { MatIconModule } from '@angular/material/icon';
import { MatTabsModule } from '@angular/material/tabs';
import { MatSelectModule } from '@angular/material/select';
import { MatOptionModule } from '@angular/material/core';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { MatChipsModule } from '@angular/material/chips';
import { UpdateBottomSheetComponent } from './utilities/update-bottom-sheet.component';
import { CreateDialogComponent } from './utilities/create-dialog.component';
import { PreviewDialogComponent, PreviewDialogData } from './utilities/preview-dialog.component';
import { ConnectivityIndicatorComponent } from './connectivity-indicator/connectivity-indicator.component';
import { LocalStorageService, LocalTicket, TicketStatus } from './services/local-storage.service';
import { MeetingService } from './services/meeting.service';
import { TicketService } from './services/ticket.service';

@Component({
  selector: 'app-root',
  standalone: true,
  imports: [
    CommonModule,
    FormsModule,
    RouterModule,
    MatGridListModule,
    MatButtonModule,
    MatExpansionModule,
    MatCheckboxModule,
    MatDialogModule,
    MatBottomSheetModule,
    MatListModule,
    MatFormFieldModule,
    MatInputModule,
    MatDividerModule,
    MatToolbarModule,
    MatCardModule,
    MatIconModule,
    MatTabsModule,
    MatSelectModule,
    MatOptionModule,
    MatProgressSpinnerModule,
    MatChipsModule,
    ConnectivityIndicatorComponent
  ],
  templateUrl: './app.component.html',
  styleUrl: './app.component.scss'
})
export class AppComponent implements OnInit {
  files: any[] = [];
  ticketsString: string = '';
  ticketsMeeting = false;
  ticketsSprint = false;
  ticketsIds = false;
  ticketsBacklog = false;

  sprintNumber = '';
  fetchedTickets: any[] = [];
  fetchedSummaries: any[] = [];
  filteredTranscripts: any[] = [];
  transcriptSearchQuery: string = '';
  filteredTickets: any[] = [];
  ticketSearchQuery: string = '';

  newPoint = '';
  topicsList: { text: string; selected: boolean }[] = [];
  sprintList: { sprintId: string, sprintName: string }[] = [];
  selectedSprints: string[] = [];
  isLoading = false;
  isRouteActive = false;
  sidenavOpen = true;

  constructor(
    private http: HttpClient,
    private dialog: MatDialog,
    private bottomSheet: MatBottomSheet,
    private router: Router,
    private localStorageService: LocalStorageService,
    private meetingService: MeetingService,
    private ticketService: TicketService
  ) { }

  ngOnInit() {
    this.filteredTranscripts = [...this.fetchedSummaries];
    this.filteredTickets = [...this.fetchedTickets];

    this.router.events.pipe(
      filter(event => event instanceof NavigationEnd)
    ).subscribe((event: any) => {
      this.updateRouteState(event.url);
    });

    this.updateRouteState(this.router.url);

    // Automatically migrate localStorage tickets to OpenSearch on startup
    this.migrateTicketsOnStartup();
  }

  private async migrateTicketsOnStartup() {
    try {
      const result = await this.ticketService.migrateLocalStorageTickets();
      if (result.migrated > 0) {
        console.log(`✅ Auto-migration: ${result.migrated} tickets moved to backend`);
      }
    } catch (error) {
      console.error('Migration failed:', error);
    }
  }

  private updateRouteState(url: string) {
    const isHomePage = url === '/' || url === '' || url === '/#';
    this.isRouteActive = !isHomePage;
  }

  toggleSidenav() {
    this.sidenavOpen = !this.sidenavOpen;
  }

  triggerFileInput() {
    const fileInput = document.getElementById('fileInput') as HTMLInputElement;
    if (fileInput) {
      fileInput.click();
    }
  }

  getSelectedTopicsCount(): number {
    return this.topicsList.filter(t => t.selected).length;
  }

  getSelectedTicketsCount(): number {
    return this.fetchedTickets.filter(t => t.selected).length;
  }

  showTranscriptionErrorIfEmpty(): boolean {
    const transIds = this.fetchedSummaries.filter(s => s.selected).map(s => s.transId);
    if (transIds.length === 0) {
      this.bottomSheet.open(UpdateBottomSheetComponent, {
        data: {
          error: 'Choose the transcriptions to consider'
        }
      });
      return true;
    }
    return false;
  }

  onFileSelected(event: any) {
    const uploadedFiles = Array.from(event.target.files) as File[];
    if (uploadedFiles.length === 0) return;

    const formData = new FormData();
    uploadedFiles.forEach(file => formData.append('files', file));
    this.isLoading = true;

    this.http.post<any>('/transcripts', formData).subscribe({
      next: (response) => {
        const summaries = response?.summaries || [];
        const meetingIds = response?.meetingIds || [];

        const summariesWithMeetings = summaries.map((summary: any, index: number) => ({
          ...summary,
          meetingId: meetingIds[index] || null,
          selected: false
        }));

        this.fetchedSummaries = this.fetchedSummaries.concat(summariesWithMeetings);
        this.filterTranscripts();
        this.isLoading = false;
      },
      error: () => {
        this.isLoading = false;
      }
    });
  }

  openCreateDialog() {
    this.dialog.open(CreateDialogComponent, {
      data: this.files.filter(f => f.selected).map(f => f.name)
    });
  }

  fetchTickets() {
    const sprintIds = this.selectedSprints;
    const ticketIds = this.ticketsString.split(',').map(id => id.trim()).filter(id => id);
    const transIds = this.fetchedSummaries.filter(s => s.selected).map(s => s.transId);
    const backlog = this.ticketsBacklog;

    // Validate that at least one filter is provided
    if (sprintIds.length === 0 && ticketIds.length === 0 && transIds.length === 0 && !backlog) {
      this.bottomSheet.open(UpdateBottomSheetComponent, {
        data: {
          error: 'Please select at least one filter: Sprint, Ticket IDs, Transcripts, or Backlog'
        }
      });
      return;
    }

    this.isLoading = true;
    const payload = { sprintIds, ticketIds, transIds, backlog };

    this.http.post<any>(`/tickets/search`, payload)
      .subscribe({
        next: (res) => {
          this.fetchedTickets = res.tickets || [];
          this.filterTickets();
          this.isLoading = false;
        },
        error: () => {
          this.isLoading = false;
        }
      });
  }

  filterTickets() {
    if (!this.ticketSearchQuery || this.ticketSearchQuery.trim() === '') {
      this.filteredTickets = [...this.fetchedTickets];
      return;
    }

    const query = this.ticketSearchQuery.toLowerCase().trim();
    this.filteredTickets = this.fetchedTickets.filter(ticket => {
      const matchesId = ticket.ticketId?.toLowerCase().includes(query);
      const matchesTitle = ticket.title?.toLowerCase().includes(query);
      const matchesDescription = ticket.description?.toLowerCase().includes(query);
      return matchesId || matchesTitle || matchesDescription;
    });
  }

  previewUpdateTickets() {
    if (this.showTranscriptionErrorIfEmpty()) return;
    if (this.fetchedTickets.filter(t => t.selected).length === 0) {
      this.bottomSheet.open(UpdateBottomSheetComponent, {
        data: {
          error: 'Choose at least one ticket'
        }
      });
      return;
    }

    this.isLoading = true;
    const ticketIds = this.fetchedTickets.filter(t => t.selected).map(t => t.ticketId);
    const transIds = this.fetchedSummaries.filter(s => s.selected).map(s => s.transId);
    const payload = { ticketIds, transIds };

    this.http.put<any>('/tickets/preview', payload)
      .subscribe({
        next: (res) => {
          const previewTickets = res.tickets || [];
          this.isLoading = false;
          const meetingId = this.fetchedSummaries.find(s => s.selected)?.meetingId || undefined;

          const dialogRef = this.dialog.open(PreviewDialogComponent, {
            data: {
              tickets: previewTickets,
              mode: 'update',
              meetingId: meetingId
            } as PreviewDialogData,
            width: '90vw',
            maxWidth: '900px',
            disableClose: false
          });

          dialogRef.afterClosed().subscribe(editedTickets => {
            if (editedTickets) {
              this.updateTicketsWithData(editedTickets);
            }
          });
        },
        error: (err) => {
          this.isLoading = false;
          this.bottomSheet.open(UpdateBottomSheetComponent, {
            data: {
              heading: 'Error while previewing updates',
              error: err.statusText
            }
          });
        }
      });
  }

  updateTicketsWithData(ticketsData: Array<{ ticketId: string, title: string, description: string }>) {
    const ticketIds = ticketsData.map(t => t.ticketId);
    const transIds = this.fetchedSummaries.filter(s => s.selected).map(s => s.transId);
    const payload = { ticketIds, transIds };

    this.http.put<any>('/tickets', payload)
      .subscribe({
        next: (res) => {
          const updatedTickets: { ticketId: string, title: string, description: string }[] = res.tickets || [];
          this.fetchedTickets = this.fetchedTickets.map(existing => {
            const updated = updatedTickets.find((t: { ticketId: string }) => t.ticketId === existing.ticketId);
            return updated ? { ...existing, ...updated } : existing;
          });

          this.bottomSheet.open(UpdateBottomSheetComponent, {
            data: {
              heading: 'Tickets Updated',
              tickets: updatedTickets
            }
          });
          this.isLoading = false;
        },
        error: (err) => {
          this.isLoading = false;
          this.bottomSheet.open(UpdateBottomSheetComponent, {
            data: {
              heading: 'Error while updating',
              error: err.statusText
            }
          });
        }
      });
  }

  updateTickets() {
    if (this.showTranscriptionErrorIfEmpty()) return;
    if (this.fetchedTickets.filter(t => t.selected).length === 0) {
      this.bottomSheet.open(UpdateBottomSheetComponent, {
        data: {
          error: 'Choose at least one ticket'
        }
      });
      return;
    }

    this.isLoading = true;
    const ticketIds = this.fetchedTickets.filter(t => t.selected).map(t => t.ticketId);
    const transIds = this.fetchedSummaries.filter(s => s.selected).map(s => s.transId);
    const payload = { ticketIds, transIds };

    this.http.put<any>('/tickets', payload)
      .subscribe({
        next: (res) => {
          const updatedTickets: { ticketId: string, title: string, description: string }[] = res.tickets || [];
          this.fetchedTickets = this.fetchedTickets.map(existing => {
            const updated = updatedTickets.find((t: { ticketId: string }) => t.ticketId === existing.ticketId);
            return updated ? { ...existing, ...updated } : existing;
          });

          this.bottomSheet.open(UpdateBottomSheetComponent, {
            data: {
              heading: 'Tickets Updated',
              tickets: updatedTickets
            }
          });
          this.isLoading = false;
        },
        error: (err) => {
          this.isLoading = false;
          this.bottomSheet.open(UpdateBottomSheetComponent, {
            data: {
              heading: 'Error while updating',
              error: err.statusText
            }
          });
        }
      });
  }

  onTranscriptionSelectionChange() {
    const selectedTransIds = this.fetchedSummaries.filter(s => s.selected).map(s => s.transId);
    if (selectedTransIds.length === 0) {
      this.topicsList = [];
      return;
    }

    this.isLoading = true;
    const queryParams = selectedTransIds.map(id => `transIds=${encodeURIComponent(id)}`).join('&');
    const url = `/topics?${queryParams}`;

    this.http.get<any>(url)
      .subscribe({
        next: (res) => {
          this.topicsList = res.topics?.map((topic: any) => ({ text: topic, selected: false })) || [];
          this.isLoading = false;
        },
        error: () => {
          this.topicsList = [];
          this.isLoading = false;
        }
      });
  }

  addPoint() {
    if (this.newPoint.trim()) {
      this.topicsList.push({ text: this.newPoint.trim(), selected: true });
      this.newPoint = '';
    }
  }

  previewCreateTickets() {
    if (this.showTranscriptionErrorIfEmpty()) return;
    if (this.topicsList.filter(p => p.selected).length === 0) {
      this.bottomSheet.open(UpdateBottomSheetComponent, {
        data: {
          error: 'Choose at least one topic'
        }
      });
      return;
    }

    this.isLoading = true;
    const transIds = this.fetchedSummaries.filter(s => s.selected).map(s => s.transId);
    const topics = this.topicsList.filter(p => p.selected).map(p => p.text);
    const payload = { transIds, topics };

    this.http.post<any>('/tickets/preview', payload)
      .subscribe({
        next: (res) => {
          const previewTickets = res.tickets || [];
          this.isLoading = false;
          const meetingId = this.fetchedSummaries.find(s => s.selected)?.meetingId || undefined;

          const dialogRef = this.dialog.open(PreviewDialogComponent, {
            data: {
              tickets: previewTickets,
              mode: 'create',
              meetingId: meetingId
            } as PreviewDialogData,
            width: '90vw',
            maxWidth: '900px',
            disableClose: false
          });

          dialogRef.afterClosed().subscribe(editedTickets => {
            if (editedTickets) {
              this.createTicketsWithData(editedTickets);
            }
          });
        },
        error: (err) => {
          this.isLoading = false;
          this.bottomSheet.open(UpdateBottomSheetComponent, {
            data: {
              heading: 'Error while previewing tickets',
              error: err.statusText
            }
          });
        }
      });
  }

  createTicketsWithData(ticketsData: Array<{ title: string, description: string }>) {
    const selectedSummaries = this.fetchedSummaries.filter(s => s.selected);
    const transIds = selectedSummaries.map(s => s.transId);
    const topics = ticketsData.map(t => t.title);
    const payload = { transIds, topics };

    this.http.post<any>('/tickets', payload)
      .subscribe({
        next: async (res) => {
          try {
            const createdTickets: { ticketId: string, title: string, description: string }[] = res.tickets || [];
            const meetingId: string | null = selectedSummaries[0]?.meetingId || null;

            // Save tickets to backend OpenSearch (for chat agent) and localStorage (for offline cache)
            for (let i = 0; i < createdTickets.length; i++) {
              const ticket = createdTickets[i];
              
              try {
                // Save to backend OpenSearch first (so chat agent can find it)
                const backendTicket = await this.ticketService.createLocalTicket(
                  ticket.title,
                  ticket.description || '',
                  meetingId || undefined
                );
                
                console.log('✅ Ticket saved to backend:', backendTicket.ticketId);
                
                // Also save to localStorage as cache
                const localTicket: LocalTicket = {
                  localId: backendTicket.ticketId,
                  jiraId: ticket.ticketId || null,
                  title: ticket.title,
                  description: ticket.description || '',
                  status: ticket.ticketId ? TicketStatus.SYNCED : TicketStatus.PENDING,
                  createdAt: new Date(),
                  modifiedAt: new Date(),
                  syncedAt: ticket.ticketId ? new Date() : null,
                  syncError: null,
                  retryCount: 0,
                  meetingId: meetingId,
                  metadata: {
                    transIds: transIds,
                    topics: topics
                  }
                };
                
                await this.localStorageService.saveTicket(localTicket);
                
                if (meetingId) {
                  this.meetingService.linkTicketToMeeting(meetingId, {
                    localId: localTicket.localId,
                    jiraId: localTicket.jiraId || undefined,
                    title: localTicket.title,
                    status: localTicket.status
                  }).catch(() => { });
                }
              } catch (error) {
                console.error('Error saving ticket:', error);
              }
            }

            if (meetingId) {
              this.meetingService.clearCache();
            }

            // Tickets saved successfully
            alert(`${createdTickets.length} ticket(s) created successfully! View them in the Tickets tab.`);
          } catch (e) {
            alert('Error saving tickets to localStorage');
          }

          this.isLoading = false;
        },
        error: (err) => {
          this.isLoading = false;
          alert('Error creating tickets: ' + err.statusText);
        }
      });
  }

  createTickets() {
    if (this.showTranscriptionErrorIfEmpty()) return;
    if (this.topicsList.filter(p => p.selected).length === 0) {
      this.bottomSheet.open(UpdateBottomSheetComponent, {
        data: {
          error: 'Choose at least one topic'
        }
      });
      return;
    }

    this.isLoading = true;
    const selectedSummaries = this.fetchedSummaries.filter(s => s.selected);
    const transIds = selectedSummaries.map(s => s.transId);
    const topics = this.topicsList.filter(p => p.selected).map(p => p.text);
    const payload = { transIds, topics };

    this.http.post<any>('/tickets', payload)
      .subscribe({
        next: async (res) => {
          try {
            const createdTickets: { ticketId: string, title: string, description: string }[] = res.tickets || [];
            const meetingId: string | null = selectedSummaries[0]?.meetingId || null;

            // Save tickets to backend OpenSearch (for chat agent) and localStorage (for offline cache)
            for (let i = 0; i < createdTickets.length; i++) {
              const ticket = createdTickets[i];
              
              try {
                // Save to backend OpenSearch first (so chat agent can find it)
                const backendTicket = await this.ticketService.createLocalTicket(
                  ticket.title,
                  ticket.description || '',
                  meetingId || undefined
                );
                
                console.log('✅ Ticket saved to backend:', backendTicket.ticketId);
                
                // Also save to localStorage as cache
                const localTicket: LocalTicket = {
                  localId: backendTicket.ticketId,
                  jiraId: ticket.ticketId || null,
                  title: ticket.title,
                  description: ticket.description || '',
                  status: ticket.ticketId ? TicketStatus.SYNCED : TicketStatus.PENDING,
                  createdAt: new Date(),
                  modifiedAt: new Date(),
                  syncedAt: ticket.ticketId ? new Date() : null,
                  syncError: null,
                  retryCount: 0,
                  meetingId: meetingId,
                  metadata: {
                    transIds: transIds,
                    topics: topics
                  }
                };
                
                await this.localStorageService.saveTicket(localTicket);
                
                if (meetingId) {
                  this.meetingService.linkTicketToMeeting(meetingId, {
                    localId: localTicket.localId,
                    jiraId: localTicket.jiraId || undefined,
                    title: localTicket.title,
                    status: localTicket.status
                  }).catch(() => { });
                }
              } catch (error) {
                console.error('Error saving ticket:', error);
              }
            }

            if (meetingId) {
              this.meetingService.clearCache();
            }

            this.bottomSheet.open(UpdateBottomSheetComponent, {
              data: {
                heading: 'Tickets Created',
                tickets: createdTickets
              }
            });
          } catch (e) {
            // Silent error handling
          }

          this.isLoading = false;
        },
        error: (err) => {
          this.isLoading = false;
          this.bottomSheet.open(UpdateBottomSheetComponent, {
            data: {
              heading: 'Error while creating tickets',
              error: err.statusText
            }
          });
        }
      });
  }

  onSprintCheckboxChange() {
    if (this.ticketsSprint) {
      this.isLoading = true;
      this.http.get<any>('/sprints').subscribe({
        next: (response) => {
          this.sprintList = response?.sprints || [];
          this.isLoading = false;
        },
        error: () => {
          this.isLoading = false;
        }
      });
    } else {
      this.sprintList = [];
      this.selectedSprints = [];
    }
  }

  isGetButtonDisabled(): boolean {
    if (this.ticketsSprint && this.selectedSprints.length === 0) {
      return true;
    }
    if (this.ticketsIds) {
      const validTicketIds = this.ticketsString.split(',').map(id => id.trim()).filter(id => id);
      if (validTicketIds.length === 0) {
        return true;
      }
    }
    return false;
  }

  onTicketIdsCheckboxChange() {
    // Placeholder
  }

  filterTranscripts() {
    if (!this.transcriptSearchQuery || this.transcriptSearchQuery.trim() === '') {
      this.filteredTranscripts = [...this.fetchedSummaries];
      return;
    }

    const query = this.transcriptSearchQuery.toLowerCase().trim();
    this.filteredTranscripts = this.fetchedSummaries.filter(summary => {
      const matchesId = summary.transId?.toLowerCase().includes(query);
      const matchesSummary = summary.summary?.toLowerCase().includes(query);
      const matchesMeetingId = summary.meetingId?.toLowerCase().includes(query);
      return matchesId || matchesSummary || matchesMeetingId;
    });
  }

  logout() {
    // Logout functionality
  }
}
