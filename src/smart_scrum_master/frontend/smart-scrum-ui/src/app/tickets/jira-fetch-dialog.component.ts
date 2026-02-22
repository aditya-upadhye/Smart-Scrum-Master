import { Component, OnInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { MatDialogModule, MatDialogRef } from '@angular/material/dialog';
import { MatButtonModule } from '@angular/material/button';
import { MatSelectModule } from '@angular/material/select';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { MatCheckboxModule } from '@angular/material/checkbox';
import { MatChipsModule } from '@angular/material/chips';
import { FormsModule } from '@angular/forms';
import { HttpClient } from '@angular/common/http';
import { firstValueFrom } from 'rxjs';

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

interface FetchFilters {
  sprintIds: string[];
  epicKeys: string[];
  versionIds: string[];
  backlog: boolean;
  includeAssignments: boolean;
}

@Component({
  selector: 'app-jira-fetch-dialog',
  standalone: true,
  imports: [
    CommonModule,
    MatDialogModule,
    MatButtonModule,
    MatSelectModule,
    MatFormFieldModule,
    MatProgressSpinnerModule,
    MatCheckboxModule,
    MatChipsModule,
    FormsModule
  ],
  template: `
    <h2 mat-dialog-title>Fetch Tickets from JIRA</h2>
    
    <mat-dialog-content>
      <div *ngIf="loading" class="loading-container">
        <mat-spinner diameter="40"></mat-spinner>
        <p>Loading JIRA data...</p>
      </div>

      <div *ngIf="!loading && error" class="error-message">
        <p>{{ error }}</p>
        <button mat-button (click)="loadJiraData()">Retry</button>
      </div>

      <div *ngIf="!loading && !error" class="fetch-form">
        <p class="info-text">
          Select filters to fetch tickets from JIRA. Leave empty to fetch all tickets.
        </p>

        <!-- Sprint Filter -->
        <mat-form-field appearance="outline" class="full-width">
          <mat-label>Filter by Sprint (Optional)</mat-label>
          <mat-select [(ngModel)]="filters.sprintIds" multiple>
            <mat-option *ngFor="let sprint of sprints" [value]="sprint.sprintName">
              {{ sprint.sprintName }} ({{ sprint.sprintState }})
            </mat-option>
          </mat-select>
          <mat-hint>Select one or more sprints</mat-hint>
        </mat-form-field>

        <!-- Epic Filter -->
        <mat-form-field appearance="outline" class="full-width">
          <mat-label>Filter by Epic (Optional)</mat-label>
          <mat-select [(ngModel)]="filters.epicKeys" multiple>
            <mat-option *ngFor="let epic of epics" [value]="epic.epicKey">
              {{ epic.epicKey }}: {{ epic.epicName }}
            </mat-option>
          </mat-select>
          <mat-hint>Select one or more epics</mat-hint>
        </mat-form-field>

        <!-- Version Filter -->
        <mat-form-field appearance="outline" class="full-width">
          <mat-label>Filter by Version (Optional)</mat-label>
          <mat-select [(ngModel)]="filters.versionIds" multiple>
            <mat-option *ngFor="let version of versions" [value]="version.versionId">
              {{ version.versionName }}
              <span *ngIf="version.released"> (Released)</span>
              <span *ngIf="version.archived"> (Archived)</span>
            </mat-option>
          </mat-select>
          <mat-hint>Select one or more versions</mat-hint>
        </mat-form-field>

        <!-- Backlog Checkbox -->
        <div class="checkbox-row">
          <mat-checkbox [(ngModel)]="filters.backlog">
            Include Backlog Tickets (no sprint assigned)
          </mat-checkbox>
        </div>

        <!-- Include Assignments Checkbox -->
        <div class="checkbox-row">
          <mat-checkbox [(ngModel)]="filters.includeAssignments">
            Show Assignment Information (Sprint/Epic/Version)
          </mat-checkbox>
        </div>

        <!-- Selected Filters Summary -->
        <div *ngIf="hasFilters()" class="filters-summary">
          <h4>Active Filters:</h4>
          <mat-chip-set>
            <mat-chip *ngFor="let sprint of filters.sprintIds">
              Sprint: {{ sprint }}
            </mat-chip>
            <mat-chip *ngFor="let epic of filters.epicKeys">
              Epic: {{ epic }}
            </mat-chip>
            <mat-chip *ngFor="let version of getVersionNames(filters.versionIds)">
              Version: {{ version }}
            </mat-chip>
            <mat-chip *ngIf="filters.backlog">
              Backlog
            </mat-chip>
          </mat-chip-set>
        </div>
      </div>

      <div *ngIf="fetching" class="fetching-container">
        <mat-spinner diameter="40"></mat-spinner>
        <p>Fetching tickets from JIRA...</p>
      </div>
    </mat-dialog-content>

    <mat-dialog-actions align="end">
      <button mat-button (click)="cancel()" [disabled]="fetching">Cancel</button>
      <button mat-button (click)="clearFilters()" [disabled]="fetching || !hasFilters()">
        Clear Filters
      </button>
      <button mat-raised-button color="primary" (click)="fetch()" 
              [disabled]="loading || fetching || error">
        Fetch Tickets
      </button>
    </mat-dialog-actions>
  `,
  styles: [`
    .loading-container, .fetching-container {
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

    .fetch-form {
      min-width: 500px;
      max-height: 70vh;
      overflow-y: auto;
    }

    .info-text {
      margin-bottom: 1.5rem;
      color: #666;
    }

    .full-width {
      width: 100%;
      margin-bottom: 1rem;
    }

    .checkbox-row {
      margin-bottom: 1rem;
    }

    .filters-summary {
      margin-top: 1.5rem;
      padding: 1rem;
      background: #f5f5f5;
      border-radius: 4px;
    }

    .filters-summary h4 {
      margin-top: 0;
      margin-bottom: 0.5rem;
    }

    mat-chip-set {
      margin-top: 0.5rem;
    }

    mat-dialog-actions {
      padding: 1rem;
    }
  `]
})
export class JiraFetchDialogComponent implements OnInit {
  loading = true;
  fetching = false;
  error: string | null = null;

  sprints: Sprint[] = [];
  epics: Epic[] = [];
  versions: Version[] = [];

  filters: FetchFilters = {
    sprintIds: [],
    epicKeys: [],
    versionIds: [],
    backlog: false,
    includeAssignments: true
  };

  constructor(
    private http: HttpClient,
    public dialogRef: MatDialogRef<JiraFetchDialogComponent>
  ) {}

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

  hasFilters(): boolean {
    return this.filters.sprintIds.length > 0 ||
           this.filters.epicKeys.length > 0 ||
           this.filters.versionIds.length > 0 ||
           this.filters.backlog;
  }

  clearFilters() {
    this.filters = {
      sprintIds: [],
      epicKeys: [],
      versionIds: [],
      backlog: false,
      includeAssignments: this.filters.includeAssignments
    };
  }

  getVersionNames(versionIds: string[]): string[] {
    return versionIds.map(id => {
      const version = this.versions.find(v => v.versionId === id);
      return version ? version.versionName : id;
    });
  }

  async fetch() {
    this.fetching = true;

    try {
      // Prepare search request
      const searchRequest: any = {
        includeAssignments: this.filters.includeAssignments
      };

      if (this.filters.sprintIds.length > 0) {
        searchRequest.sprintIds = this.filters.sprintIds;
      }

      if (this.filters.epicKeys.length > 0) {
        searchRequest.epicKeys = this.filters.epicKeys;
      }

      if (this.filters.versionIds.length > 0) {
        searchRequest.versionIds = this.filters.versionIds;
      }

      if (this.filters.backlog) {
        searchRequest.backlog = true;
      }

      // Call search endpoint
      const result = await firstValueFrom(
        this.http.post<any>('/tickets/search', searchRequest)
      );

      this.dialogRef.close(result);
    } catch (error: any) {
      console.error('Fetch failed:', error);
      this.error = 'Failed to fetch tickets. Please try again.';
      this.fetching = false;
    }
  }

  cancel() {
    this.dialogRef.close(null);
  }
}
