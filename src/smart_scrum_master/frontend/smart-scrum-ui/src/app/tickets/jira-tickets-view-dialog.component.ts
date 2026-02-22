import { Component, Inject } from '@angular/core';
import { CommonModule } from '@angular/common';
import { MatDialogModule, MAT_DIALOG_DATA, MatDialogRef } from '@angular/material/dialog';
import { MatButtonModule } from '@angular/material/button';
import { MatCardModule } from '@angular/material/card';
import { MatChipsModule } from '@angular/material/chips';
import { MatIconModule } from '@angular/material/icon';

interface JiraTicket {
  ticketId: string;
  title: string;
  description: string;
  assignedSprint?: { sprintId: string; sprintName: string };
  assignedEpic?: string;
  assignedVersions?: Array<{ versionId: string; versionName: string }>;
}

@Component({
  selector: 'app-jira-tickets-view-dialog',
  standalone: true,
  imports: [
    CommonModule,
    MatDialogModule,
    MatButtonModule,
    MatCardModule,
    MatChipsModule,
    MatIconModule
  ],
  template: `
    <h2 mat-dialog-title>Fetched Tickets from JIRA ({{ data.tickets.length }})</h2>
    
    <mat-dialog-content>
      <div class="tickets-container">
        <mat-card *ngFor="let ticket of data.tickets" class="ticket-card">
          <mat-card-header>
            <mat-card-title>
              <span class="ticket-id">{{ ticket.ticketId }}</span>
              {{ ticket.title }}
            </mat-card-title>
          </mat-card-header>
          
          <mat-card-content>
            <p class="description">{{ ticket.description || 'No description' }}</p>
            
            <!-- Assignment Information -->
            <div *ngIf="ticket.assignedSprint || ticket.assignedEpic || (ticket.assignedVersions && ticket.assignedVersions.length > 0)" 
                 class="assignment-section">
              <h4>Assignments:</h4>
              <div class="assignment-chips">
                <mat-chip *ngIf="ticket.assignedSprint" class="sprint-chip">
                  <mat-icon>sprint</mat-icon>
                  {{ ticket.assignedSprint.sprintName }}
                </mat-chip>
                <mat-chip *ngIf="ticket.assignedEpic" class="epic-chip">
                  <mat-icon>bookmark</mat-icon>
                  {{ ticket.assignedEpic }}
                </mat-chip>
                <mat-chip *ngFor="let version of ticket.assignedVersions" class="version-chip">
                  <mat-icon>label</mat-icon>
                  {{ version.versionName }}
                </mat-chip>
              </div>
            </div>
          </mat-card-content>
        </mat-card>
        
        <div *ngIf="data.tickets.length === 0" class="empty-state">
          <mat-icon>search_off</mat-icon>
          <p>No tickets found matching your filters</p>
        </div>
      </div>
    </mat-dialog-content>

    <mat-dialog-actions align="end">
      <button mat-button (click)="close()">Close</button>
    </mat-dialog-actions>
  `,
  styles: [`
    .tickets-container {
      max-height: 70vh;
      overflow-y: auto;
      padding: 1rem 0;
    }

    .ticket-card {
      margin-bottom: 1rem;
    }

    .ticket-id {
      color: #3f51b5;
      font-weight: 600;
      margin-right: 0.5rem;
    }

    .description {
      color: #666;
      margin: 0.5rem 0;
      white-space: pre-wrap;
    }

    .assignment-section {
      margin-top: 1rem;
      padding: 0.75rem;
      background: #f8f9fa;
      border-radius: 4px;
      border-left: 3px solid #3f51b5;
    }

    .assignment-section h4 {
      margin: 0 0 0.5rem 0;
      font-size: 12px;
      font-weight: 600;
      color: #666;
      text-transform: uppercase;
    }

    .assignment-chips {
      display: flex;
      flex-wrap: wrap;
      gap: 0.5rem;
    }

    mat-chip {
      display: inline-flex;
      align-items: center;
      gap: 4px;
      font-size: 12px;
    }

    mat-chip mat-icon {
      font-size: 16px;
      width: 16px;
      height: 16px;
    }

    .sprint-chip {
      background-color: #e3f2fd !important;
      color: #1976d2 !important;
    }

    .epic-chip {
      background-color: #f3e5f5 !important;
      color: #7b1fa2 !important;
    }

    .version-chip {
      background-color: #e8f5e9 !important;
      color: #388e3c !important;
    }

    .empty-state {
      text-align: center;
      padding: 3rem;
      color: #999;
    }

    .empty-state mat-icon {
      font-size: 64px;
      width: 64px;
      height: 64px;
      margin-bottom: 1rem;
    }

    mat-dialog-content {
      min-width: 600px;
    }
  `]
})
export class JiraTicketsViewDialogComponent {
  constructor(
    public dialogRef: MatDialogRef<JiraTicketsViewDialogComponent>,
    @Inject(MAT_DIALOG_DATA) public data: { tickets: JiraTicket[] }
  ) {}

  close() {
    this.dialogRef.close();
  }
}
