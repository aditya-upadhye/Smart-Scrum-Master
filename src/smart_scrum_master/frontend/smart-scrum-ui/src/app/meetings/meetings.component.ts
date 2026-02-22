import { CommonModule } from '@angular/common';
import { ChangeDetectorRef, Component, OnInit } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { MatBadgeModule } from '@angular/material/badge';
import { MatButtonModule } from '@angular/material/button';
import { MatCardModule } from '@angular/material/card';
import { MatCheckboxModule } from '@angular/material/checkbox';
import { MatChipsModule } from '@angular/material/chips';
import { MatNativeDateModule } from '@angular/material/core';
import { MatDatepickerModule } from '@angular/material/datepicker';
import { MatDialog, MatDialogModule } from '@angular/material/dialog';
import { MatDividerModule } from '@angular/material/divider';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatIconModule } from '@angular/material/icon';
import { MatInputModule } from '@angular/material/input';
import { MatMenuModule } from '@angular/material/menu';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { MatSnackBar, MatSnackBarModule } from '@angular/material/snack-bar';
import { MatToolbarModule } from '@angular/material/toolbar';
import { Router } from '@angular/router';
import { LocalStorageService } from '../services/local-storage.service';
import { Meeting as MeetingDetail, MeetingListItem, MeetingService } from '../services/meeting.service';
import { ConfirmDialogComponent, ConfirmDialogData } from '../shared/confirm-dialog.component';

export interface Meeting extends MeetingListItem {
  selected?: boolean;
}

@Component({
  selector: 'app-meetings',
  standalone: true,
  imports: [
    CommonModule,
    MatCardModule,
    MatToolbarModule,
    MatIconModule,
    MatButtonModule,
    MatChipsModule,
    MatFormFieldModule,
    MatInputModule,
    MatCheckboxModule,
    MatMenuModule,
    MatBadgeModule,
    MatDatepickerModule,
    MatNativeDateModule,
    MatDialogModule,
    MatSnackBarModule,
    MatProgressSpinnerModule,
    MatDividerModule,
    FormsModule
  ],
  templateUrl: './meetings.component.html',
  styleUrls: ['./meetings.component.scss']
})
export class MeetingsComponent implements OnInit {
  meetings: Meeting[] = [];
  filteredMeetings: Meeting[] = [];
  selectedMeetings: Meeting[] = [];
  searchQuery = '';
  startDate: Date | null = null;
  endDate: Date | null = null;
  isLoading = false;

  constructor(
    private router: Router,
    private dialog: MatDialog,
    private snackBar: MatSnackBar,
    private meetingService: MeetingService,
    private localStorageService: LocalStorageService,
    private cdr: ChangeDetectorRef
  ) {}

  ngOnInit() {
    this.loadMeetings();
  }

  async loadMeetings() {
    this.isLoading = true;
    try {
      const response = await this.meetingService.getRecentMeetings(50);
      if (response) {
        this.meetings = response.map(m => ({ 
          ...m, 
          selected: false,
          ticket_count: m.tickets?.length || 0,
          pending_ticket_count: m.tickets?.filter(t => !t.jiraId).length || 0
        }));
        this.applyFilters();
      }
    } catch (error) {
      console.error('Error loading meetings:', error);
      this.snackBar.open('Failed to load meetings', 'Close', { duration: 3000 });
      this.meetings = [];
      this.filteredMeetings = [];
    } finally {
      this.isLoading = false;
    }
  }

  onSearch() {
    this.applyFilters();
  }

  onDateRangeChange() {
    this.applyFilters();
  }

  applyFilters() {
    let filtered = [...this.meetings];

    // Apply search filter
    if (this.searchQuery) {
      const query = this.searchQuery.toLowerCase();
      filtered = filtered.filter(m =>
        m.summary.toLowerCase().includes(query) ||
        m.filename.toLowerCase().includes(query) ||
        m.topics.some(t => t.toLowerCase().includes(query))
      );
    }

    // Apply date range filter
    if (this.startDate) {
      filtered = filtered.filter(m => new Date(m.date) >= this.startDate!);
    }
    if (this.endDate) {
      filtered = filtered.filter(m => new Date(m.date) <= this.endDate!);
    }

    this.filteredMeetings = filtered;
  }

  onSelectionChange() {
    this.selectedMeetings = this.filteredMeetings.filter(m => m.selected);
  }

  viewMeeting(meetingId: string) {
    this.router.navigate(['/meetings', meetingId]);
  }

  hasPendingTickets(meeting: Meeting): boolean {
    return meeting.pending_ticket_count > 0;
  }

  getPendingTicketCount(meeting: Meeting): number {
    return meeting.pending_ticket_count;
  }

  async exportMeeting(meetingId: string) {
    try {
      const meeting = await this.meetingService.getMeetingById(meetingId).toPromise();
      if (meeting) {
        this.meetingService.exportMeeting(meeting);
        this.snackBar.open('Meeting exported successfully', 'Close', { duration: 3000 });
      }
    } catch (error) {
      console.error('Error exporting meeting:', error);
      this.snackBar.open('Failed to export meeting', 'Close', { duration: 3000 });
    }
  }

  async deleteMeeting(meetingId: string, deleteTickets: boolean) {
    const confirmed = await this.confirmDelete(deleteTickets, 1);
    if (!confirmed) return;

    try {
      const result = await this.meetingService.deleteMeeting(meetingId, deleteTickets);
      
      // If tickets were deleted, remove them from local storage
      if (deleteTickets && result.ticket_ids && result.ticket_ids.length > 0) {
        await this.deleteTicketsFromLocalStorage(result.ticket_ids);
      }

      // Optimistic UI update: remove the meeting immediately so the list
      // refreshes without waiting for a full backend round-trip.
      this.meetings = this.meetings.filter(m => m.id !== meetingId);
      this.applyFilters();
      this.cdr.detectChanges(); // force re-render in case Zone.js missed the mutation

      this.snackBar.open('Meeting deleted successfully', 'Close', { duration: 3000 });
    } catch (error) {
      console.error('Error deleting meeting:', error);
      this.snackBar.open('Failed to delete meeting', 'Close', { duration: 3000 });
    }
  }

  async bulkDelete(deleteTickets: boolean) {
    if (this.selectedMeetings.length === 0) {
      return;
    }

    const confirmed = await this.confirmDelete(deleteTickets, this.selectedMeetings.length);
    if (!confirmed) return;

    const meetingIds = this.selectedMeetings.map(m => m.id);
    try {
      const result = await this.meetingService.bulkDeleteMeetings(meetingIds, deleteTickets);
      
      // If tickets were deleted, remove them from local storage
      if (deleteTickets) {
        const allTicketIds = result.deleted.flatMap(d => d.ticket_ids);
        if (allTicketIds.length > 0) {
          await this.deleteTicketsFromLocalStorage(allTicketIds);
        }
      }
      
      const message = result.failed_count > 0
        ? `${result.successful} meeting(s) deleted, ${result.failed_count} failed`
        : `${result.successful} meeting(s) deleted successfully`;

      // Collect the IDs that were actually deleted successfully
      const deletedIds = new Set(result.deleted.map((d: any) => d.meeting_id));

      // Optimistic UI update: remove only successfully deleted meetings immediately
      this.meetings = this.meetings.filter(m => !deletedIds.has(m.id));
      this.selectedMeetings = [];
      this.applyFilters();
      this.cdr.detectChanges(); // force re-render in case Zone.js missed the mutation

      this.snackBar.open(message, 'Close', { duration: 3000 });
    } catch (error) {
      console.error('Error deleting meetings:', error);
      this.snackBar.open('Failed to delete meetings', 'Close', { duration: 3000 });
    }
  }

  private async deleteTicketsFromLocalStorage(ticketIds: string[]): Promise<void> {
    for (const ticketId of ticketIds) {
      try {
        await this.localStorageService.deleteTicket(ticketId);
      } catch (error) {
        console.error(`Failed to delete ticket ${ticketId} from local storage:`, error);
      }
    }
  }

  private async confirmDelete(deleteTickets: boolean, count: number = 1): Promise<boolean> {
    const message = deleteTickets
      ? `Delete ${count} meeting(s) and all associated tickets? This cannot be undone.`
      : `Delete ${count} meeting(s)? Tickets will be preserved.`;

    const dialogRef = this.dialog.open(ConfirmDialogComponent, {
      data: {
        title: 'Confirm Deletion',
        message: message,
        confirmText: 'Delete',
        cancelText: 'Cancel',
        isWarning: true
      } as ConfirmDialogData
    });

    const result = await dialogRef.afterClosed().toPromise();
    return result === true;
  }

  clearFilters() {
    this.searchQuery = '';
    this.startDate = null;
    this.endDate = null;
    this.applyFilters();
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
