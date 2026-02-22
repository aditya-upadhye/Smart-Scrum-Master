import { Component, Inject, OnInit } from '@angular/core';
import { MAT_DIALOG_DATA, MatDialog, MatDialogModule, MatDialogRef } from '@angular/material/dialog';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { MatButtonModule } from '@angular/material/button';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { MatCardModule } from '@angular/material/card';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { MatIconModule } from '@angular/material/icon';
import { MatSelectModule } from '@angular/material/select';
import { MatSnackBar, MatSnackBarModule } from '@angular/material/snack-bar';
import { HttpClient } from '@angular/common/http';
import { ConfirmDialogComponent } from '../shared/confirm-dialog.component';
import { TicketService } from '../services/ticket.service';

export interface PreviewDialogData {
  tickets: Array<{
    ticketId: string | null;
    title: string;
    description: string;
    jiraUrl?: string;
  }>;
  mode: 'create' | 'update';
  meetingId?: string;
  topics?: string[];
  transIds?: string[];
}

@Component({
  selector: 'app-preview-dialog',
  standalone: true,
  imports: [
    CommonModule,
    FormsModule,
    MatDialogModule,
    MatButtonModule,
    MatFormFieldModule,
    MatInputModule,
    MatCardModule,
    MatProgressSpinnerModule,
    MatIconModule,
    MatSelectModule,
    MatSnackBarModule
  ],
  template: `
    <h1 mat-dialog-title>
      <mat-icon>preview</mat-icon>
      {{ data.mode === 'create' ? 'Preview New Tickets' : 'Preview Ticket Updates' }}
    </h1>
    
    <div mat-dialog-content class="preview-content">
      <!-- Loading Spinner -->
      <div *ngIf="isCreating" class="loading-overlay">
        <mat-spinner diameter="60"></mat-spinner>
        <p class="loading-text">Creating tickets in JIRA...</p>
      </div>

      <div *ngIf="data.tickets.length === 0" class="no-preview">
        <mat-icon>info</mat-icon>
        <p>No preview available</p>
      </div>

      <!-- Assignment Options (only for create mode) -->
      <mat-card *ngIf="data.mode === 'create' && data.tickets.length > 0" class="assignment-card">
        <mat-card-header>
          <mat-card-title>
            <mat-icon>assignment</mat-icon>
            Assignment Options (Optional)
          </mat-card-title>
        </mat-card-header>
        <mat-card-content class="assignment-options">
          <mat-form-field appearance="outline" class="assignment-field">
            <mat-label>Sprint</mat-label>
            <mat-select [(ngModel)]="selectedSprintId" placeholder="Select sprint">
              <mat-option [value]="null">None</mat-option>
              <mat-option *ngFor="let sprint of sprints" [value]="sprint.id">
                {{ sprint.name }}
              </mat-option>
            </mat-select>
            <mat-icon matPrefix>directions_run</mat-icon>
          </mat-form-field>

          <mat-form-field appearance="outline" class="assignment-field">
            <mat-label>Epic</mat-label>
            <mat-select [(ngModel)]="selectedEpicKey" placeholder="Select epic">
              <mat-option [value]="null">None</mat-option>
              <mat-option *ngFor="let epic of epics" [value]="epic.key">
                {{ epic.name }}
              </mat-option>
            </mat-select>
            <mat-icon matPrefix>book</mat-icon>
          </mat-form-field>

          <mat-form-field appearance="outline" class="assignment-field">
            <mat-label>Version</mat-label>
            <mat-select [(ngModel)]="selectedVersionId" placeholder="Select version">
              <mat-option [value]="null">None</mat-option>
              <mat-option *ngFor="let version of versions" [value]="version.id">
                {{ version.name }}
              </mat-option>
            </mat-select>
            <mat-icon matPrefix>label</mat-icon>
          </mat-form-field>
        </mat-card-content>
      </mat-card>

      <mat-card *ngFor="let ticket of data.tickets; let i = index" class="ticket-preview-card">
        <mat-card-header>
          <mat-card-title>
            <mat-icon color="primary">{{ data.mode === 'create' ? 'add_circle' : 'edit' }}</mat-icon>
            <span *ngIf="data.mode === 'create'">New Ticket</span>
            <a *ngIf="data.mode === 'update' && ticket.jiraUrl" 
               [href]="ticket.jiraUrl" 
               target="_blank" 
               class="jira-link"
               (click)="$event.stopPropagation()">
              {{ ticket.ticketId }}
              <mat-icon class="external-link-icon">open_in_new</mat-icon>
            </a>
            <span *ngIf="data.mode === 'update' && !ticket.jiraUrl">{{ ticket.ticketId }}</span>
          </mat-card-title>
          <mat-card-subtitle *ngIf="data.meetingId" class="meeting-id-badge">
            <mat-icon>event_note</mat-icon>
            Meeting: {{ data.meetingId.substring(0, 8) }}...
          </mat-card-subtitle>
        </mat-card-header>
        
        <mat-card-content>
          <mat-form-field appearance="outline" class="full-width">
            <mat-label>Title</mat-label>
            <input matInput [(ngModel)]="ticket.title" placeholder="Enter ticket title">
          </mat-form-field>

          <mat-form-field appearance="outline" class="full-width">
            <mat-label>Description</mat-label>
            <textarea 
              matInput 
              [(ngModel)]="ticket.description" 
              placeholder="Enter ticket description"
              rows="8"
              cdkTextareaAutosize
              #autosize="cdkTextareaAutosize"
              cdkAutosizeMinRows="8"
              cdkAutosizeMaxRows="20">
            </textarea>
          </mat-form-field>
        </mat-card-content>
      </mat-card>
    </div>

    <div mat-dialog-actions align="end">
      <button mat-button (click)="onCancel()" [disabled]="isCreating">
        <mat-icon>close</mat-icon>
        Cancel
      </button>
      <button mat-raised-button color="primary" (click)="onProceed()" [disabled]="!isValid() || isCreating">
        <mat-icon>{{ data.mode === 'create' ? 'add' : 'update' }}</mat-icon>
        {{ data.mode === 'create' ? 'Create Tickets' : 'Update Tickets' }}
      </button>
    </div>
  `,
  styles: [`
    :host {
      display: block;
      background: linear-gradient(135deg, rgba(102, 126, 234, 0.03) 0%, rgba(118, 75, 162, 0.03) 100%);
    }

    h1[mat-dialog-title] {
      display: flex;
      align-items: center;
      gap: 12px;
      color: #667eea !important;
      font-weight: 700;
      font-size: 1.5rem;
      padding: 24px;
      margin: 0;
      background: white;
      border-bottom: 3px solid #667eea;
    }

    .preview-content {
      width: 100%;
      max-height: 70vh;
      overflow-y: auto;
      overflow-x: hidden;
      padding: 24px;
      box-sizing: border-box;
    }

    .preview-content::-webkit-scrollbar { width: 10px; }
    .preview-content::-webkit-scrollbar-track { background: transparent; }
    .preview-content::-webkit-scrollbar-thumb {
      background: linear-gradient(180deg, #667eea 0%, #764ba2 100%);
      border-radius: 10px;
    }

    .no-preview {
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      padding: 60px;
      color: #999;
    }

    .no-preview mat-icon {
      font-size: 64px;
      width: 64px;
      height: 64px;
      margin-bottom: 20px;
      color: #667eea;
    }

    .ticket-preview-card {
      margin-bottom: 24px;
      border-radius: 16px;
      box-shadow: 0 4px 20px rgba(102, 126, 234, 0.15);
      border: 2px solid rgba(102, 126, 234, 0.1);
      transition: all 0.3s;
      position: relative;
      overflow: hidden;
    }

    .ticket-preview-card::before {
      content: '';
      position: absolute;
      top: 0;
      left: 0;
      right: 0;
      height: 4px;
      background: linear-gradient(90deg, #667eea 0%, #764ba2 50%, #f093fb 100%);
    }

    .ticket-preview-card:hover {
      box-shadow: 0 8px 32px rgba(102, 126, 234, 0.25);
      transform: translateY(-2px);
    }

    .ticket-preview-card:last-child {
      margin-bottom: 0;
    }

    mat-card-header {
      margin-bottom: 20px;
      padding-top: 8px;
      background: linear-gradient(135deg, rgba(102, 126, 234, 0.05) 0%, rgba(118, 75, 162, 0.05) 100%);
    }

    mat-card-title {
      display: flex;
      align-items: center;
      gap: 10px;
      font-size: 1.2rem;
      font-weight: 700;
      color: #667eea !important;
    }

    mat-card-title mat-icon {
      color: #667eea !important;
    }

    .meeting-id-badge {
      display: flex;
      align-items: center;
      gap: 6px;
      font-size: 0.85rem;
      color: #999 !important;
      font-family: 'Courier New', monospace;
      margin-top: 8px;
      padding: 6px 12px;
      background: rgba(0, 0, 0, 0.03);
      border-radius: 12px;
      width: fit-content;
    }

    .meeting-id-badge mat-icon {
      font-size: 16px;
      width: 16px;
      height: 16px;
      color: #999 !important;
    }

    .full-width {
      width: 100%;
      box-sizing: border-box;
    }

    mat-form-field {
      margin-bottom: 12px;
      box-sizing: border-box;
    }

    mat-card-content {
      box-sizing: border-box;
      overflow: hidden;
    }

    ::ng-deep .mat-mdc-text-field-wrapper {
      background: white !important;
    }

    ::ng-deep .mat-mdc-form-field-focus-overlay {
      background: rgba(102, 126, 234, 0.05) !important;
    }

    ::ng-deep input,
    ::ng-deep textarea {
      color: #333 !important;
      font-weight: 500;
    }

    textarea {
      font-family: 'Courier New', monospace;
      font-size: 0.95rem;
      line-height: 1.6;
      width: 100%;
      box-sizing: border-box;
      word-wrap: break-word;
      white-space: pre-wrap;
    }

    input {
      width: 100%;
      box-sizing: border-box;
    }

    [mat-dialog-actions] {
      padding: 20px 24px;
      margin: 0;
      background: white;
      border-top: 2px solid rgba(102, 126, 234, 0.1);
      gap: 12px;
    }

    button {
      border-radius: 24px;
      font-weight: 600;
      min-width: 140px;
      height: 44px;
    }

    button mat-icon {
      margin-right: 6px;
    }

    button[mat-raised-button] {
      background: linear-gradient(135deg, #667eea 0%, #764ba2 100%) !important;
      box-shadow: 0 4px 12px rgba(102, 126, 234, 0.3);
    }

    button[mat-raised-button]:hover:not(:disabled) {
      transform: translateY(-2px);
      box-shadow: 0 6px 20px rgba(102, 126, 234, 0.4);
    }

    .jira-link {
      color: #667eea;
      text-decoration: none;
      display: inline-flex;
      align-items: center;
      gap: 6px;
      font-weight: 700;
      transition: all 0.2s;
    }

    .jira-link:hover {
      color: #764ba2;
      text-decoration: underline;
    }

    .external-link-icon {
      font-size: 18px;
      width: 18px;
      height: 18px;
    }

    .loading-overlay {
      position: absolute;
      top: 0;
      left: 0;
      right: 0;
      bottom: 0;
      background: rgba(255, 255, 255, 0.95);
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      z-index: 1000;
      gap: 20px;
    }

    .loading-text {
      font-size: 1.1rem;
      font-weight: 600;
      color: #667eea;
      margin: 0;
    }

    .assignment-card {
      margin-bottom: 24px;
      border-radius: 16px;
      box-shadow: 0 4px 20px rgba(102, 126, 234, 0.15);
      border: 2px solid rgba(102, 126, 234, 0.2);
      background: linear-gradient(135deg, rgba(102, 126, 234, 0.05) 0%, rgba(118, 75, 162, 0.05) 100%);
    }

    .assignment-card mat-card-title {
      display: flex;
      align-items: center;
      gap: 10px;
      font-size: 1.1rem;
      font-weight: 700;
      color: #667eea !important;
    }

    .assignment-options {
      display: flex;
      gap: 16px;
      flex-wrap: wrap;
      padding: 16px 0;
    }

    .assignment-field {
      flex: 1;
      min-width: 200px;
    }
  `]
})
export class PreviewDialogComponent implements OnInit {
  isCreating = false;
  sprints: any[] = [];
  epics: any[] = [];
  versions: any[] = [];
  selectedSprintId: number | null = null;
  selectedEpicKey: string | null = null;
  selectedVersionId: number | null = null;

  constructor(
    public dialogRef: MatDialogRef<PreviewDialogComponent>,
    @Inject(MAT_DIALOG_DATA) public data: PreviewDialogData,
    private dialog: MatDialog,
    private ticketService: TicketService,
    private snackBar: MatSnackBar,
    private http: HttpClient
  ) { }

  ngOnInit(): void {
    // Load sprints, epics, and versions for create mode
    if (this.data.mode === 'create') {
      this.loadAssignmentOptions();
    }
  }

  loadAssignmentOptions(): void {
    // Load sprints
    this.ticketService.getSprints().subscribe({
      next: (response) => {
        this.sprints = response.sprints || [];
      },
      error: (error) => {
        console.error('Failed to load sprints:', error);
      }
    });

    // Load epics
    this.ticketService.getEpics().subscribe({
      next: (response) => {
        this.epics = response.epics || [];
      },
      error: (error) => {
        console.error('Failed to load epics:', error);
      }
    });

    // Load versions
    this.ticketService.getVersions().subscribe({
      next: (response) => {
        this.versions = response.versions || [];
      },
      error: (error) => {
        console.error('Failed to load versions:', error);
      }
    });
  }

  onCancel(): void {
    this.dialogRef.close(null);
  }

  onProceed(): void {
    if (this.data.mode === 'update') {
      // Show confirmation dialog for updates
      const confirmDialog = this.dialog.open(ConfirmDialogComponent, {
        width: '450px',
        data: {
          title: 'Confirm Ticket Updates',
          message: `Are you sure you want to update ${this.data.tickets.length} ticket(s) in JIRA? This action cannot be undone.`,
          confirmText: 'Yes, Update',
          cancelText: 'Cancel'
        }
      });

      confirmDialog.afterClosed().subscribe(confirmed => {
        if (confirmed) {
          this.updateTickets();
        }
      });
    } else {
      // For create mode, create tickets with assignments
      this.createTickets();
    }
  }

  createTickets(): void {
    this.isCreating = true;

    // Use the edited ticket data from the preview
    const ticketsToCreate = this.data.tickets.map((ticket, index) => ({
      localId: `preview-${Date.now()}-${index}`, // Generate unique localId
      title: ticket.title,
      description: ticket.description,
      meetingId: this.data.meetingId || null,
      metadata: {
        topics: this.data.topics || [],
        transIds: this.data.transIds || []
      }
    }));

    const request: any = {
      tickets: ticketsToCreate
    };

    // Add assignment options if selected
    if (this.selectedSprintId) {
      request.sprintId = this.selectedSprintId;
    }
    if (this.selectedEpicKey) {
      request.epicKey = this.selectedEpicKey;
    }
    if (this.selectedVersionId) {
      request.versionId = this.selectedVersionId;
    }

    // Use bulk create endpoint with edited ticket data
    this.http.post<{ results: any[]; total: number; successful: number; failed: number }>('/tickets/bulk', request).subscribe({
      next: (response) => {
        this.isCreating = false;
        const successCount = response.successful || response.results.filter((r: any) => r.status === 'success').length;
        const failedCount = response.failed || response.results.filter((r: any) => r.status === 'failed').length;
        
        if (failedCount > 0) {
          this.snackBar.open(
            `⚠️ Created ${successCount} ticket(s), ${failedCount} failed`,
            'Close',
            { duration: 7000, panelClass: ['warning-snackbar'] }
          );
        } else {
          this.snackBar.open(
            `✅ Successfully created ${successCount} ticket(s) in JIRA!`,
            'Close',
            { duration: 5000, panelClass: ['success-snackbar'] }
          );
        }
        this.dialogRef.close({ success: true, results: response.results });
      },
      error: (error) => {
        this.isCreating = false;
        this.snackBar.open(
          `❌ Failed to create tickets: ${error.error?.detail || error.message}`,
          'Close',
          { duration: 7000, panelClass: ['error-snackbar'] }
        );
      }
    });
  }

  updateTickets(): void {
    this.isCreating = true;

    // Prepare bulk update request with edited ticket data
    const updates = this.data.tickets
      .filter(t => t.ticketId)
      .map(t => ({
        localId: t.ticketId, // Using ticketId as localId for tracking
        jiraId: t.ticketId,
        title: t.title,
        description: t.description
      }));

    const request = {
      updates: updates
    };

    this.http.put<{ results: any[]; total: number; successful: number; failed: number }>('/tickets/bulk', request).subscribe({
      next: (response) => {
        this.isCreating = false;
        const successCount = response.successful || response.results.filter((r: any) => r.status === 'success').length;
        const failedCount = response.failed || response.results.filter((r: any) => r.status === 'failed').length;
        
        if (failedCount > 0) {
          this.snackBar.open(
            `⚠️ Updated ${successCount} ticket(s), ${failedCount} failed`,
            'Close',
            { duration: 7000, panelClass: ['warning-snackbar'] }
          );
        } else {
          this.snackBar.open(
            `✅ Successfully updated ${successCount} ticket(s) in JIRA!`,
            'Close',
            { duration: 5000, panelClass: ['success-snackbar'] }
          );
        }
        this.dialogRef.close({ success: true, results: response.results });
      },
      error: (error) => {
        this.isCreating = false;
        this.snackBar.open(
          `❌ Failed to update tickets: ${error.error?.detail || error.message}`,
          'Close',
          { duration: 7000, panelClass: ['error-snackbar'] }
        );
      }
    });
  }

  isValid(): boolean {
    return this.data.tickets.every(ticket =>
      ticket.title && ticket.title.trim().length > 0 &&
      ticket.description && ticket.description.trim().length > 0
    );
  }
}
