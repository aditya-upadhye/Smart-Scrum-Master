import { Component, Inject, OnInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { MatDialogModule, MAT_DIALOG_DATA, MatDialogRef } from '@angular/material/dialog';
import { MatButtonModule } from '@angular/material/button';
import { MatSelectModule } from '@angular/material/select';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { FormsModule } from '@angular/forms';
import { HttpClient } from '@angular/common/http';
import { firstValueFrom } from 'rxjs';

interface Ticket {
  localId: string;
  title: string;
  description: string;
  status: string;
}

interface Sprint {
  sprintId: string;
  sprintName: string;
  sprintState: string;
}

interface Epic {
  epicId: string;
  epicKey: string;
  epicName: string;
}

interface Version {
  versionId: string;
  versionName: string;
  released: boolean;
  archived: boolean;
}

interface TicketAssignment {
  localId: string;
  sprintId?: string;
  epicKey?: string;
  versionId?: string;
}

@Component({
  selector: 'app-enhanced-sync-dialog',
  standalone: true,
  imports: [
    CommonModule,
    MatDialogModule,
    MatButtonModule,
    MatSelectModule,
    MatFormFieldModule,
    MatProgressSpinnerModule,
    FormsModule
  ],
  template: `
    <h2 mat-dialog-title>Sync Tickets to JIRA</h2>
    
    <mat-dialog-content>
      <div *ngIf="loading" class="loading-container">
        <mat-spinner diameter="40"></mat-spinner>
        <p>Loading JIRA data...</p>
      </div>

      <div *ngIf="!loading && error" class="error-message">
        <p>{{ error }}</p>
        <button mat-button (click)="loadJiraData()">Retry</button>
      </div>

      <div *ngIf="!loading && !error" class="sync-form">
        <p class="info-text">
          Syncing {{ data.tickets.length }} ticket(s) to JIRA.
          Optionally assign them to a sprint, epic, or version.
        </p>

        <!-- Global Assignment Section -->
        <div class="global-assignment">
          <h3>Apply to All Tickets</h3>
          
          <mat-form-field appearance="outline" class="full-width">
            <mat-label>Sprint (Optional)</mat-label>
            <mat-select [(ngModel)]="globalAssignment.sprintId">
              <mat-option [value]="null">None</mat-option>
              <mat-option *ngFor="let sprint of sprints" [value]="sprint.sprintId">
                {{ sprint.sprintName }} ({{ sprint.sprintState }})
              </mat-option>
            </mat-select>
          </mat-form-field>

          <mat-form-field appearance="outline" class="full-width">
            <mat-label>Epic (Optional)</mat-label>
            <mat-select [(ngModel)]="globalAssignment.epicKey">
              <mat-option [value]="null">None</mat-option>
              <mat-option *ngFor="let epic of epics" [value]="epic.epicKey">
                {{ epic.epicKey }}: {{ epic.epicName }}
              </mat-option>
            </mat-select>
          </mat-form-field>

          <mat-form-field appearance="outline" class="full-width">
            <mat-label>Version (Optional)</mat-label>
            <mat-select [(ngModel)]="globalAssignment.versionId">
              <mat-option [value]="null">None</mat-option>
              <mat-option *ngFor="let version of versions" [value]="version.versionId">
                {{ version.versionName }}
                <span *ngIf="version.released"> (Released)</span>
                <span *ngIf="version.archived"> (Archived)</span>
              </mat-option>
            </mat-select>
          </mat-form-field>

          <button mat-raised-button color="primary" (click)="applyToAll()" class="apply-button">
            Apply to All
          </button>
        </div>

        <!-- Individual Ticket Assignments -->
        <div class="individual-assignments">
          <h3>Individual Ticket Assignments</h3>
          
          <div *ngFor="let ticket of data.tickets; let i = index" class="ticket-assignment">
            <h4>{{ ticket.title }}</h4>
            
            <div class="assignment-row">
              <mat-form-field appearance="outline">
                <mat-label>Sprint</mat-label>
                <mat-select [(ngModel)]="ticketAssignments[i].sprintId">
                  <mat-option [value]="null">None</mat-option>
                  <mat-option *ngFor="let sprint of sprints" [value]="sprint.sprintId">
                    {{ sprint.sprintName }}
                  </mat-option>
                </mat-select>
              </mat-form-field>

              <mat-form-field appearance="outline">
                <mat-label>Epic</mat-label>
                <mat-select [(ngModel)]="ticketAssignments[i].epicKey">
                  <mat-option [value]="null">None</mat-option>
                  <mat-option *ngFor="let epic of epics" [value]="epic.epicKey">
                    {{ epic.epicKey }}
                  </mat-option>
                </mat-select>
              </mat-form-field>

              <mat-form-field appearance="outline">
                <mat-label>Version</mat-label>
                <mat-select [(ngModel)]="ticketAssignments[i].versionId">
                  <mat-option [value]="null">None</mat-option>
                  <mat-option *ngFor="let version of versions" [value]="version.versionId">
                    {{ version.versionName }}
                  </mat-option>
                </mat-select>
              </mat-form-field>
            </div>
          </div>
        </div>
      </div>

      <div *ngIf="syncing" class="syncing-container">
        <mat-spinner diameter="40"></mat-spinner>
        <p>Syncing tickets to JIRA...</p>
      </div>
    </mat-dialog-content>

    <mat-dialog-actions align="end">
      <button mat-button (click)="cancel()" [disabled]="syncing">Cancel</button>
      <button mat-raised-button color="primary" (click)="sync()" 
              [disabled]="loading || syncing || error">
        Sync to JIRA
      </button>
    </mat-dialog-actions>
  `,
  styles: [`
    .loading-container, .syncing-container {
      display: flex;
      flex-direction: column;
      align-items: center;
      padding: 2rem;
    }

    .error-message {
      color: #f44336;
      padding: 1rem;
      text-align: center;
    }

    .sync-form {
      min-width: 600px;
      max-height: 70vh;
      overflow-y: auto;
    }

    .info-text {
      margin-bottom: 1.5rem;
      color: #666;
    }

    .global-assignment {
      background: #f5f5f5;
      padding: 1rem;
      border-radius: 4px;
      margin-bottom: 2rem;
    }

    .global-assignment h3 {
      margin-top: 0;
      margin-bottom: 1rem;
    }

    .full-width {
      width: 100%;
      margin-bottom: 1rem;
    }

    .apply-button {
      width: 100%;
    }

    .individual-assignments h3 {
      margin-bottom: 1rem;
    }

    .ticket-assignment {
      border: 1px solid #ddd;
      padding: 1rem;
      margin-bottom: 1rem;
      border-radius: 4px;
    }

    .ticket-assignment h4 {
      margin-top: 0;
      margin-bottom: 1rem;
      color: #333;
    }

    .assignment-row {
      display: grid;
      grid-template-columns: 1fr 1fr 1fr;
      gap: 1rem;
    }

    mat-dialog-actions {
      padding: 1rem;
    }
  `]
})
export class EnhancedSyncDialogComponent implements OnInit {
  loading = true;
  syncing = false;
  error: string | null = null;

  sprints: Sprint[] = [];
  epics: Epic[] = [];
  versions: Version[] = [];

  globalAssignment: TicketAssignment = {
    localId: '',
    sprintId: undefined,
    epicKey: undefined,
    versionId: undefined
  };

  ticketAssignments: TicketAssignment[] = [];

  constructor(
    private http: HttpClient,
    public dialogRef: MatDialogRef<EnhancedSyncDialogComponent>,
    @Inject(MAT_DIALOG_DATA) public data: { tickets: Ticket[] }
  ) {
    // Initialize ticket assignments
    this.ticketAssignments = data.tickets.map(ticket => ({
      localId: ticket.localId,
      sprintId: undefined,
      epicKey: undefined,
      versionId: undefined
    }));
  }

  ngOnInit() {
    this.loadJiraData();
  }

  async loadJiraData() {
    this.loading = true;
    this.error = null;

    try {
      // Load sprints, epics, and versions in parallel
      const [sprintsRes, epicsRes, versionsRes] = await Promise.all([
        firstValueFrom(this.http.get<{ sprints: Sprint[] }>('/sprints')),
        firstValueFrom(this.http.get<{ epics: Epic[] }>('/epics')),
        firstValueFrom(this.http.get<{ versions: Version[] }>('/versions'))
      ]);

      this.sprints = sprintsRes.sprints;
      this.epics = epicsRes.epics;
      this.versions = versionsRes.versions;

      this.loading = false;
    } catch (error: any) {
      console.error('Failed to load JIRA data:', error);
      this.error = 'Failed to load JIRA data. Please check your connection and credentials.';
      this.loading = false;
    }
  }

  applyToAll() {
    // Apply global assignment to all tickets
    this.ticketAssignments = this.ticketAssignments.map(assignment => ({
      ...assignment,
      sprintId: this.globalAssignment.sprintId,
      epicKey: this.globalAssignment.epicKey,
      versionId: this.globalAssignment.versionId
    }));
  }

  async sync() {
    this.syncing = true;

    try {
      // Prepare enhanced ticket data
      const enhancedTickets = this.data.tickets.map((ticket, index) => ({
        localId: ticket.localId,
        title: ticket.title,
        description: ticket.description,
        sprintId: this.ticketAssignments[index].sprintId || undefined,
        epicKey: this.ticketAssignments[index].epicKey || undefined,
        versionId: this.ticketAssignments[index].versionId || undefined
      }));

      // Call enhanced bulk create endpoint
      const result = await firstValueFrom(
        this.http.post<any>('/tickets/bulk-enhanced', { tickets: enhancedTickets })
      );

      this.dialogRef.close(result);
    } catch (error: any) {
      console.error('Sync failed:', error);
      this.error = 'Failed to sync tickets. Please try again.';
      this.syncing = false;
    }
  }

  cancel() {
    this.dialogRef.close(null);
  }
}
