import { Component, Inject } from '@angular/core';
import { CommonModule } from '@angular/common';
import { MAT_DIALOG_DATA, MatDialogModule, MatDialogRef } from '@angular/material/dialog';
import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';
import { MatListModule } from '@angular/material/list';
import { BulkSyncResult } from '../services/sync.service';

@Component({
  selector: 'app-sync-result-dialog',
  standalone: true,
  imports: [
    CommonModule,
    MatDialogModule,
    MatButtonModule,
    MatIconModule,
    MatListModule
  ],
  template: `
    <h2 mat-dialog-title>
      <mat-icon [color]="data.failed === 0 ? 'primary' : 'warn'">
        {{ data.failed === 0 ? 'check_circle' : 'warning' }}
      </mat-icon>
      Sync Complete
    </h2>
    
    <mat-dialog-content>
      <div class="summary-section">
        <div class="summary-item success">
          <mat-icon>check_circle</mat-icon>
          <span class="count">{{ data.successful }}</span>
          <span class="label">Successful</span>
        </div>
        
        <div class="summary-item failed" *ngIf="data.failed > 0">
          <mat-icon>error</mat-icon>
          <span class="count">{{ data.failed }}</span>
          <span class="label">Failed</span>
        </div>
        
        <div class="summary-item total">
          <mat-icon>assignment</mat-icon>
          <span class="count">{{ data.total }}</span>
          <span class="label">Total</span>
        </div>
      </div>
      
      <div *ngIf="failedResults.length > 0" class="failed-details">
        <h3>Failed Tickets:</h3>
        <mat-list>
          <mat-list-item *ngFor="let result of failedResults">
            <mat-icon matListItemIcon color="warn">error</mat-icon>
            <div matListItemTitle>{{ getTicketTitle(result.localId) }}</div>
            <div matListItemLine class="error-message">{{ result.error }}</div>
          </mat-list-item>
        </mat-list>
      </div>
    </mat-dialog-content>
    
    <mat-dialog-actions align="end">
      <button mat-button (click)="close()">Close</button>
      <button mat-raised-button color="primary" (click)="close()" cdkFocusInitial>
        OK
      </button>
    </mat-dialog-actions>
  `,
  styles: [`
    h2 {
      display: flex;
      align-items: center;
      gap: 12px;
      
      mat-icon {
        font-size: 32px;
        width: 32px;
        height: 32px;
      }
    }
    
    .summary-section {
      display: flex;
      justify-content: space-around;
      gap: 24px;
      padding: 24px 0;
      border-bottom: 1px solid #e0e0e0;
      margin-bottom: 16px;
    }
    
    .summary-item {
      display: flex;
      flex-direction: column;
      align-items: center;
      gap: 8px;
      
      mat-icon {
        font-size: 48px;
        width: 48px;
        height: 48px;
      }
      
      .count {
        font-size: 32px;
        font-weight: 600;
      }
      
      .label {
        font-size: 14px;
        color: #666;
        text-transform: uppercase;
        letter-spacing: 0.5px;
      }
      
      &.success {
        mat-icon {
          color: #4caf50;
        }
        .count {
          color: #4caf50;
        }
      }
      
      &.failed {
        mat-icon {
          color: #f44336;
        }
        .count {
          color: #f44336;
        }
      }
      
      &.total {
        mat-icon {
          color: #2196f3;
        }
        .count {
          color: #2196f3;
        }
      }
    }
    
    .failed-details {
      h3 {
        margin: 16px 0 8px 0;
        color: #f44336;
        font-size: 16px;
      }
      
      .error-message {
        color: #666;
        font-size: 12px;
      }
    }
  `]
})
export class SyncResultDialogComponent {
  failedResults: any[];

  constructor(
    public dialogRef: MatDialogRef<SyncResultDialogComponent>,
    @Inject(MAT_DIALOG_DATA) public data: BulkSyncResult
  ) {
    this.failedResults = data.results.filter(r => r.status === 'failed');
  }

  close(): void {
    this.dialogRef.close();
  }

  getTicketTitle(localId: string): string {
    // Try to find the ticket title from the result
    // In a real implementation, you might pass ticket titles in the data
    return `Ticket ${localId.substring(0, 8)}...`;
  }
}
