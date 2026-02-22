import { Component, Inject, OnInit } from '@angular/core';
import { MAT_DIALOG_DATA, MatDialogModule, MatDialogRef } from '@angular/material/dialog';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { MatButtonModule } from '@angular/material/button';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { MatCardModule } from '@angular/material/card';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { MatIconModule } from '@angular/material/icon';
import { MatSelectModule } from '@angular/material/select';
import { MatCheckboxModule } from '@angular/material/checkbox';
import { HttpClient } from '@angular/common/http';

export interface PreviewWithFiltersDialogData {
  tickets: Array<{
    ticketId: string | null;
    title: string;
    description: string;
    jiraUrl?: string;
  }>;
  mode: 'create' | 'update';
  meetingId?: string;
}

export interface PreviewWithFiltersResult {
  tickets: Array<{
    ticketId: string | null;
    title: string;
    description: string;
  }>;
  epicKey?: string;
  sprintId?: string;
  toBacklog?: boolean;
}

@Component({
  selector: 'app-preview-with-filters-dialog',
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
    MatCheckboxModule
  ],
  template: `
    <h1 mat-dialog-title>
      <mat-icon>preview</mat-icon>
      {{ data.mode === 'create' ? 'Preview & Configure New Tickets' : 'Preview Ticket Updates' }}
    </h1>
    
    <div mat-dialog-content class="preview-content">
      <!-- Filter Options Section -->
      <div *ngIf="data.mode === 'create'" class="filters-section">
        <h3>
          <mat-icon>tune</mat-icon>
          Assignment Options (Optional)
        </h3>
        
        <div class="filters-grid">
          <mat-form-field appearance="outline" class="filter-field">
            <mat-label>Epic (Optional)</mat-label>
            <mat-select [(ngModel)]="selectedEpicKey" placeholder="Select Epic">
              <mat-option [value]="null">None</mat-option>
              <mat-option *ngFor="let epic of epics" [value]="epic.key">
                {{ epic.key }} - {{ epic.name }}
              </mat-option>
            </mat-select>
            <mat-icon matSuffix>flag</mat-icon>
          </mat-form-field>

          <mat-form-field appearance="outline" class="filter-field">
            <mat-label>Sprint (Optional)</mat-label>
            <mat-select [(ngModel)]="selectedSprintId" placeholder="Select Sprint">
              <mat-option [value]="null">None</mat-option>
              <mat-option *ngFor="let sprint of sprints" [value]="sprint.sprintId">
                {{ sprint.sprintName }} ({{ sprint.sprintState }})
              </mat-option>
            </mat-select>
            <mat-icon matSuffix>sprint</mat-icon>
          </mat-form-field>

          <div class="checkbox-field">
            <mat-checkbox [(ngModel)]="toBacklog">
              <mat-icon>backlog</mat-icon>
              Send to Backlog
            </mat-checkbox>
          </div>
        </div>

        <div *ngIf="loadingFilters" class="loading-filters">
          <mat-spinner diameter="24"></mat-spinner>
          <span>Loading options...</span>
        </div>
      </div>

      <!-- Tickets Preview Section -->
      <div class="tickets-section">
        <h3 *ngIf="data.mode === 'create'">
          <mat-icon>list_alt</mat-icon>
          Tickets to Create ({{ data.tickets.length }})
        </h3>

        <div *ngIf="data.tickets.length === 0" class="no-preview">
          <mat-icon>info</mat-icon>
          <p>No preview available</p>
        </div>

        <mat-card *ngFor="let ticket of data.tickets; let i = index" class="ticket-preview-card">
          <mat-card-header>
            <mat-card-title>
              <mat-icon color="primary">{{ data.mode === 'create' ? 'add_circle' : 'edit' }}</mat-icon>
              <span *ngIf="data.mode === 'create'">Ticket {{ i + 1 }}</span>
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
                rows="6"
                cdkTextareaAutosize
                #autosize="cdkTextareaAutosize"
                cdkAutosizeMinRows="6"
                cdkAutosizeMaxRows="15">
              </textarea>
            </mat-form-field>
          </mat-card-content>
        </mat-card>
      </div>
    </div>

    <div mat-dialog-actions align="end">
      <button mat-button (click)="onCancel()">
        <mat-icon>close</mat-icon>
        Cancel
      </button>
      <button mat-raised-button color="primary" (click)="onProceed()" [disabled]="!isValid()">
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

    .filters-section {
      background: white;
      border-radius: 12px;
      padding: 20px;
      margin-bottom: 24px;
      box-shadow: 0 2px 12px rgba(102, 126, 234, 0.1);
      border: 2px solid rgba(102, 126, 234, 0.1);
    }

    .filters-section h3 {
      display: flex;
      align-items: center;
      gap: 8px;
      color: #667eea;
      font-weight: 600;
      margin: 0 0 16px 0;
      font-size: 1.1rem;
    }

    .filters-grid {
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 16px;
      align-items: start;
    }

    .filter-field {
      width: 100%;
    }

    .checkbox-field {
      display: flex;
      align-items: center;
      padding-top: 8px;
    }

    .checkbox-field mat-checkbox {
      display: flex;
      align-items: center;
      gap: 8px;
    }

    .loading-filters {
      display: flex;
      align-items: center;
      gap: 12px;
      padding: 12px;
      color: #667eea;
      font-size: 0.9rem;
    }

    .tickets-section h3 {
      display: flex;
      align-items: center;
      gap: 8px;
      color: #667eea;
      font-weight: 600;
      margin: 0 0 16px 0;
      font-size: 1.1rem;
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
      margin-bottom: 16px;
      border-radius: 12px;
      box-shadow: 0 2px 12px rgba(102, 126, 234, 0.1);
      border: 2px solid rgba(102, 126, 234, 0.1);
      transition: all 0.3s;
    }

    .ticket-preview-card:hover {
      box-shadow: 0 4px 20px rgba(102, 126, 234, 0.2);
      transform: translateY(-2px);
    }

    mat-card-header {
      margin-bottom: 16px;
      background: linear-gradient(135deg, rgba(102, 126, 234, 0.05) 0%, rgba(118, 75, 162, 0.05) 100%);
    }

    mat-card-title {
      display: flex;
      align-items: center;
      gap: 10px;
      font-size: 1.1rem;
      font-weight: 600;
      color: #667eea !important;
    }

    .full-width {
      width: 100%;
    }

    mat-form-field {
      margin-bottom: 12px;
    }

    .jira-link {
      color: #667eea;
      text-decoration: none;
      display: flex;
      align-items: center;
      gap: 4px;
    }

    .jira-link:hover {
      text-decoration: underline;
    }

    .external-link-icon {
      font-size: 16px;
      width: 16px;
      height: 16px;
    }

    [mat-dialog-actions] {
      padding: 16px 24px;
      background: white;
      border-top: 1px solid rgba(0, 0, 0, 0.1);
    }

    button {
      display: flex;
      align-items: center;
      gap: 8px;
    }
  `]
})
export class PreviewWithFiltersDialogComponent implements OnInit {
  selectedEpicKey: string | null = null;
  selectedSprintId: string | null = null;
  toBacklog: boolean = false;

  epics: Array<{ key: string; name: string }> = [];
  sprints: Array<{ sprintId: string; sprintName: string; sprintState: string }> = [];
  loadingFilters = false;

  constructor(
    public dialogRef: MatDialogRef<PreviewWithFiltersDialogComponent>,
    @Inject(MAT_DIALOG_DATA) public data: PreviewWithFiltersDialogData,
    private http: HttpClient
  ) { }

  ngOnInit() {
    if (this.data.mode === 'create') {
      this.loadFilterOptions();
    }
  }

  loadFilterOptions() {
    this.loadingFilters = true;

    // Load sprints
    this.http.get<any>('/sprints').subscribe({
      next: (response) => {
        this.sprints = response.sprints || [];
        this.loadingFilters = false;
      },
      error: (error) => {
        console.error('Failed to load sprints:', error);
        this.loadingFilters = false;
      }
    });

    // Load epics directly from /epics endpoint instead of searching tickets
    this.http.get<any>('/epics').subscribe({
      next: (response) => {
        this.epics = response.epics?.map((epic: any) => ({
          key: epic.key,
          name: epic.name || epic.key
        })) || [];
      },
      error: (error) => {
        console.error('Failed to load epics:', error);
        // Epics are optional, so don't block on failure
      }
    });
  }

  isValid(): boolean {
    return this.data.tickets.every(ticket =>
      ticket.title && ticket.title.trim().length > 0
    );
  }

  onCancel() {
    this.dialogRef.close(null);
  }

  onProceed() {
    if (!this.isValid()) {
      return;
    }

    const result: PreviewWithFiltersResult = {
      tickets: this.data.tickets,
      epicKey: this.selectedEpicKey || undefined,
      sprintId: this.selectedSprintId || undefined,
      toBacklog: this.toBacklog || undefined
    };

    this.dialogRef.close(result);
  }
}
