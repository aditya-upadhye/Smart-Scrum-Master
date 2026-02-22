import { Component, OnInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { ActivatedRoute, Router } from '@angular/router';
import { firstValueFrom } from 'rxjs';
import { MatCardModule } from '@angular/material/card';
import { MatToolbarModule } from '@angular/material/toolbar';
import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';
import { MatMenuModule } from '@angular/material/menu';
import { MatListModule } from '@angular/material/list';
import { MatChipsModule } from '@angular/material/chips';
import { MatExpansionModule } from '@angular/material/expansion';
import { MatSnackBar, MatSnackBarModule } from '@angular/material/snack-bar';
import { MatDialog } from '@angular/material/dialog';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { MatTooltipModule } from '@angular/material/tooltip';
import { MatDividerModule } from '@angular/material/divider';
import { MeetingService, Meeting } from '../../services/meeting.service';
import { TicketService } from '../../services/ticket.service';
import { LocalStorageService } from '../../services/local-storage.service';
import { ConfirmDialogComponent } from '../../shared/confirm-dialog.component';
import { PreviewWithFiltersDialogComponent } from '../../utilities/preview-with-filters-dialog.component';

@Component({
  selector: 'app-meeting-detail',
  standalone: true,
  imports: [
    CommonModule,
    MatCardModule,
    MatToolbarModule,
    MatButtonModule,
    MatIconModule,
    MatMenuModule,
    MatListModule,
    MatChipsModule,
    MatExpansionModule,
    MatSnackBarModule,
    MatProgressSpinnerModule,
    MatTooltipModule,
    MatDividerModule
  ],
  templateUrl: './meeting-detail.component.html',
  styleUrls: ['./meeting-detail.component.scss']
})
export class MeetingDetailComponent implements OnInit {
  meeting: Meeting | null = null;
  loading = true;
  meetingId: string = '';
  generatingTickets = false;

  constructor(
    private route: ActivatedRoute,
    private router: Router,
    private meetingService: MeetingService,
    private ticketService: TicketService,
    private localStorageService: LocalStorageService,
    private snackBar: MatSnackBar,
    private dialog: MatDialog
  ) { }

  ngOnInit(): void {
    this.route.params.subscribe(params => {
      this.meetingId = params['id'];
      this.loadMeeting();
    });
  }

  async loadMeeting(): Promise<void> {
    try {
      this.loading = true;
      this.meeting = await firstValueFrom(this.meetingService.getMeetingById(this.meetingId));
    } catch (error) {
      console.error('Failed to load meeting:', error);
      this.snackBar.open('Failed to load meeting details', 'Close', { duration: 3000 });
    } finally {
      this.loading = false;
    }
  }

  goBack(): void {
    this.router.navigate(['/meetings']);
  }

  async exportMeeting(): Promise<void> {
    if (!this.meeting) return;

    try {
      const dataStr = JSON.stringify(this.meeting, null, 2);
      const dataBlob = new Blob([dataStr], { type: 'application/json' });
      const url = URL.createObjectURL(dataBlob);
      const link = document.createElement('a');
      link.href = url;
      link.download = `meeting_${this.meeting.id}.json`;
      link.click();
      URL.revokeObjectURL(url);
      this.snackBar.open('Meeting exported successfully', 'Close', { duration: 3000 });
    } catch (error) {
      console.error('Failed to export meeting:', error);
      this.snackBar.open('Failed to export meeting', 'Close', { duration: 3000 });
    }
  }

  async deleteMeeting(deleteTickets: boolean): Promise<void> {
    const message = deleteTickets
      ? 'Delete this meeting and all associated tickets? This cannot be undone.'
      : 'Delete this meeting? Tickets will be preserved.';

    const dialogRef = this.dialog.open(ConfirmDialogComponent, {
      data: { message, title: 'Confirm Deletion' }
    });

    const confirmed = await dialogRef.afterClosed().toPromise();
    if (!confirmed) return;

    try {
      await this.meetingService.deleteMeeting(this.meetingId, deleteTickets);
      this.snackBar.open('Meeting deleted successfully', 'Close', { duration: 3000 });
      this.router.navigate(['/meetings']);
    } catch (error) {
      console.error('Failed to delete meeting:', error);
      this.snackBar.open('Failed to delete meeting', 'Close', { duration: 3000 });
    }
  }

  async deleteTicket(ticketId: string): Promise<void> {
    const dialogRef = this.dialog.open(ConfirmDialogComponent, {
      data: {
        message: 'Delete this ticket from the meeting?',
        title: 'Confirm Ticket Deletion'
      }
    });

    const confirmed = await dialogRef.afterClosed().toPromise();
    if (!confirmed) return;

    try {
      await this.meetingService.deleteTicketFromMeeting(this.meetingId, ticketId);
      this.snackBar.open('Ticket deleted successfully', 'Close', { duration: 3000 });
      await this.loadMeeting(); // Reload meeting data
    } catch (error) {
      console.error('Failed to delete ticket:', error);
      this.snackBar.open('Failed to delete ticket', 'Close', { duration: 3000 });
    }
  }

  copyTranscript(): void {
    if (!this.meeting?.full_text) return;

    navigator.clipboard.writeText(this.meeting.full_text).then(
      () => {
        this.snackBar.open('Transcript copied to clipboard', 'Close', { duration: 2000 });
      },
      (err) => {
        console.error('Failed to copy transcript:', err);
        this.snackBar.open('Failed to copy transcript', 'Close', { duration: 3000 });
      }
    );
  }

  exportTranscript(): void {
    if (!this.meeting?.full_text) return;

    try {
      const dataBlob = new Blob([this.meeting.full_text], { type: 'text/plain' });
      const url = URL.createObjectURL(dataBlob);
      const link = document.createElement('a');
      link.href = url;
      link.download = `transcript_${this.meeting.id}.txt`;
      link.click();
      URL.revokeObjectURL(url);
      this.snackBar.open('Transcript exported successfully', 'Close', { duration: 3000 });
    } catch (error) {
      console.error('Failed to export transcript:', error);
      this.snackBar.open('Failed to export transcript', 'Close', { duration: 3000 });
    }
  }

  navigateToTicket(ticket: any): void {
    // Navigate to tickets page - the tickets component will handle filtering/highlighting
    this.router.navigate(['/tickets'], {
      queryParams: {
        highlight: ticket.localId || ticket.jiraId
      }
    });
  }

  async generateTickets(): Promise<void> {
    if (!this.meeting || !this.meeting.topics || this.meeting.topics.length === 0) {
      this.snackBar.open('No topics available to generate tickets', 'Close', { duration: 3000 });
      return;
    }

    try {
      this.generatingTickets = true;

      // Step 1: Get preview of tickets
      const previewResponse = await this.ticketService.previewTickets(
        this.meeting.topics,
        [this.meeting.filename]
      );

      if (!previewResponse || !previewResponse.tickets || previewResponse.tickets.length === 0) {
        this.snackBar.open('No tickets generated from topics', 'Close', { duration: 3000 });
        this.generatingTickets = false;
        return;
      }

      // Keep spinner visible while showing preview dialog
      // Step 2: Show preview dialog with filters
      const dialogRef = this.dialog.open(PreviewWithFiltersDialogComponent, {
        data: {
          tickets: previewResponse.tickets,
          mode: 'create',
          meetingId: this.meetingId
        },
        width: '900px',
        maxHeight: '90vh',
        disableClose: true
      });

      const result = await firstValueFrom(dialogRef.afterClosed());

      if (!result) {
        // User cancelled - hide spinner
        this.generatingTickets = false;
        return;
      }

      // Step 3: Create tickets with selected filters (spinner still visible)
      const response = await this.ticketService.createTickets(
        this.meeting.topics,
        [this.meeting.filename],
        result.epicKey,
        result.sprintId,
        result.toBacklog
      );

      if (response && response.tickets && response.tickets.length > 0) {
        // Store tickets locally and link to meeting
        for (const ticket of response.tickets) {
          const localTicket = {
            localId: crypto.randomUUID(),
            title: ticket.title,
            description: ticket.description,
            status: ticket.ticketId ? 'SYNCED' as any : 'PENDING' as any,
            jiraId: ticket.ticketId || null,
            metadata: {
              transIds: [this.meeting.filename],
              topics: this.meeting.topics
            },
            meetingId: this.meetingId,
            createdAt: new Date(),
            modifiedAt: new Date(),
            syncedAt: ticket.ticketId ? new Date() : null,
            syncError: null,
            retryCount: 0
          };

          // Save to local storage
          await this.localStorageService.saveTicket(localTicket);

          // Link ticket to meeting
          try {
            await this.meetingService.linkTicketToMeeting(this.meetingId, {
              localId: localTicket.localId,
              jiraId: localTicket.jiraId,
              title: localTicket.title,
              status: localTicket.status
            });
          } catch (linkError) {
            console.error('Failed to link ticket to meeting:', linkError);
            // Continue even if linking fails
          }
        }

        this.snackBar.open(`Generated ${response.tickets.length} ticket(s) successfully`, 'Close', { duration: 3000 });
        await this.loadMeeting(); // Reload to show new tickets
      } else {
        this.snackBar.open('No tickets were generated', 'Close', { duration: 3000 });
      }
    } catch (error) {
      console.error('Failed to generate tickets:', error);
      this.snackBar.open('Failed to generate tickets', 'Close', { duration: 3000 });
    } finally {
      this.generatingTickets = false;
    }
  }
}
